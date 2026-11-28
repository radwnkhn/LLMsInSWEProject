import json

import httpx
import numpy as np
import pytest

from app.llm.client import KeyFrame, LLMMessage, LLMRequest
from app.llm.providers import ClaudeClient
from app.pricing import ModelPrice, PriceTable
from app.testing.fakes import ScriptedLLM
from tests.vlm_rep_experiment import assess_clip, combined_result, repeated_estimate, sample_frames, validate_count


@pytest.fixture
def frames():
    return [KeyFrame(i, i / 4, None, b"jpg") for i in range(17)]


@pytest.fixture
def reply():
    return {
        "exercise": "squat", "variation": "bodyweight", "sufficient_evidence": True,
        "rep_count": 2, "withhold_reason": None, "excluded_movements": [],
        "repetitions": [
            {"start": start, "turn": start + 0.5, "end": start + 1,
             "start_evidence": "Standing", "turn_evidence": "Hips lowered", "end_evidence": "Standing again",
             "visible_reference": "body"}
            for start in (0.5, 2.5)
        ],
    }


def test_blind_request_sends_ordered_images_and_timestamps(frames, reply):
    llm = ScriptedLLM([json.dumps(reply)])
    prices = PriceTable({llm.model: ModelPrice(2, 10)})

    result = assess_clip(llm, frames, prices)

    assert result["estimate"]["rep_count"] == 2
    assert llm.requests[0].images == frames
    request_text = llm.requests[0].messages[0].content
    assert "0.000, 0.250, 0.500" in request_text
    assert request_text.endswith("4.000")
    assert llm.requests[0].payload == {}
    assert result["cost_usd"] == pytest.approx(.0007)
    assert result["api_seconds"] >= 0


def test_sampling_covers_the_entire_clip_at_four_frames_per_second():
    image = np.zeros((40, 30, 3), dtype=np.uint8)
    frames = sample_frames((i, image, i / 20) for i in range(44))

    assert [f.timestamp for f in frames] == [0, .25, .5, .75, 1, 1.25, 1.5, 1.75, 2, 2.15]
    assert all(frame.jpeg.startswith(b"\xff\xd8") and frame.rep is None for frame in frames)


@pytest.mark.parametrize("change, problem", [
    ({"rep_count": 3}, "count_interval_mismatch"),
    ({"rep_count": "2"}, "invalid_schema"),
    ({"withhold_reason": "Part of the set was obscured"}, "contradictory_reply"),
    ({"sufficient_evidence": False, "withhold_reason": "Arm obscured"}, "contradictory_reply"),
    ({"excluded_movements": [{"start": 1.75, "end": 2.25, "kind": "ambiguous", "evidence": "Arm hidden"}]},
     "ambiguous_movement"),
    ({"excluded_movements": [{"start": 0.75, "end": 1.25, "kind": "incomplete_rep", "evidence": "No return"}]},
     "contradictory_reply"),
])
def test_inconsistent_counts_are_withheld(frames, reply, change, problem):
    assert validate_count(json.dumps(reply | change), frames)[1] == problem


@pytest.mark.parametrize("change, problem", [
    ({"start": 1.25, "turn": 2.75}, "overlapping_repetitions"),
    ({"end": 4.25}, "invalid_timestamps"),
    ({"turn": 3.1}, "invalid_timestamps"),
    ({"turn": 3.75}, "invalid_timestamps"),
    ({"turn_evidence": "   "}, "invalid_schema"),
    ({"turn_evidence": "Standing"}, "missing_phase_evidence"),
])
def test_invalid_rep_evidence_is_withheld(frames, reply, change, problem):
    reply["repetitions"][1].update(change)
    assert validate_count(json.dumps(reply), frames)[1] == problem


def test_model_abstention_and_invalid_json_are_distinct(frames, reply):
    reply.update(rep_count=None, repetitions=[], sufficient_evidence=False, withhold_reason="Occluded")
    assert validate_count(json.dumps(reply), frames)[1] == "insufficient_evidence"
    assert validate_count("half a JSON object {", frames)[1] == "invalid_schema"


def test_api_failure_becomes_a_withheld_result(frames):
    class FailedProvider:
        def complete(self, request):
            raise httpx.ReadTimeout("details should be private")

    result = assess_clip(FailedProvider(), frames, PriceTable({}))

    assert result["estimate"] is None
    assert result["reason"] == "provider_error"
    assert result["cost_usd"] is None
    assert "details should be private" not in str(result)


def test_claude_can_request_an_experiment_budget_and_keep_the_coaching_default():
    sent = []

    def send(request):
        sent.append(json.loads(request.content)["max_tokens"])
        return httpx.Response(200, json={"content": []})

    with httpx.Client(transport=httpx.MockTransport(send)) as http:
        client = ClaudeClient("fake", http=http)
        client.complete(LLMRequest("System", [LLMMessage("user", "Count reps")], []))
        client.complete(LLMRequest("System", [LLMMessage("user", "Count reps")], [], max_output_tokens=6144))

    assert sent == [2048, 6144]


def test_hybrid_replay_preserves_pose_counts_and_requires_selected_exercise(frames, reply):
    estimate, _ = validate_count(json.dumps(reply), frames)

    assert combined_result(4, "squat", estimate) == (4, "pose")
    assert combined_result(None, "bench_press", estimate) == (None, "exercise_mismatch")
    assert combined_result(None, "squat", estimate) == (2, "vlm_limited")
    assert combined_result(None, "squat", None) == (None, "withheld")


@pytest.mark.parametrize(("change", "problem"), [
    ({}, None),
    ({"rep_count": 3}, "count_interval_mismatch"),
    ({"variation": "a" * 201}, "invalid_schema"),
    ({"cue": "Unsupported coaching"}, "invalid_schema"),
])
def test_claude_native_schema_preserves_local_validation(frames, reply, change, problem):
    sent = []

    def send(request):
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"content": [{"type": "text", "text": json.dumps(reply | change)}]})

    with httpx.Client(transport=httpx.MockTransport(send)) as http:
        client = ClaudeClient("fake", http=http)
        result = assess_clip(client, frames, PriceTable({}), structured=True)
        client.complete(LLMRequest("Coach", [LLMMessage("user", "Give feedback")], []))

    fmt = sent[0]["output_config"]["format"]
    assert fmt["type"] == "json_schema"
    assert fmt["schema"]["additionalProperties"] is False
    definitions = fmt["schema"]["$defs"]
    assert definitions["Repetition"]["properties"]["turn"]["type"] == "number"
    assert definitions["Repetition"]["properties"]["visible_reference"]["enum"] == ["body", "equipment"]
    assert all(key not in json.dumps(fmt) for key in ("minimum", "minLength", "maxLength"))
    assert "output_config" not in sent[1]
    assert result["reason"] == problem


def test_repeated_estimate_requires_agreement_and_exercise_consistency(reply):
    assert repeated_estimate([reply, reply], "squat") == (2, "vlm_limited")
    assert repeated_estimate([reply, None], "squat") == (None, "withheld")
    assert repeated_estimate([reply, reply | {"rep_count": 3}], "squat") == (None, "count_disagreement")
    assert repeated_estimate([reply, reply | {"exercise": "bench_press"}], "squat") == (None, "exercise_mismatch")
