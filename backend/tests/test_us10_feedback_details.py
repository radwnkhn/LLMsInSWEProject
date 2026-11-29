"""US-10: additional feedback stays tied to the measurements and saved fault rules."""
from tests.helpers import signup, upload_ok


def test_us10_prompt_requests_an_explanation_of_the_set_fix_and_next_set_focus():
    from app.llm.prompt import SYSTEM_PROMPT
    assert "In explanation, describe the observed movement" in SYSTEM_PROMPT
    assert "Do not invent additional faults" in SYSTEM_PROMPT


def test_us10_fault_details_show_the_validated_rep_value_and_saved_threshold(client):
    headers, _ = signup(client)
    aid = upload_ok(client, headers)
    result = client.get(f"/analyses/{aid}", headers=headers).json()
    fix = result["top_fix"]
    evidence = fix["evidence"]
    rep = next(rep for rep in result["measurements"] if rep["rep"] == evidence["rep"])
    assert evidence["value"] == rep["metrics"][evidence["metric"]]
    assert evidence["label"] and evidence["unit"] == "°"
    assert evidence["threshold"] == 10 and evidence["direction"] == "above"


def test_us10_rep_measurement_columns_have_plain_labels_and_exclude_unmeasurable_checks(client):
    headers, _ = signup(client)
    aid = upload_ok(client, headers)
    result = client.get(f"/analyses/{aid}", headers=headers).json()
    columns = {column["metric"]: column for column in result["measurement_columns"]}
    assert columns["knee_angle_min_deg"]["label"] == "Projected knee angle"
    assert columns["torso_lean_increase_deg"]["unit"] == "°"
    assert "knee_valgus_deg" not in columns  # This clip is a side view.
