from fractions import Fraction
from pathlib import Path

import av
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.pose import FrameReference, PoseFrame
from app.privacy import FACE_BLUR_MESSAGE, _blur_frame, blur_faces_in_video
from app.services import build_test_services
from app.testing.fakes import FakeVideoBackend
from app.uploads import BLURRED_REUPLOAD_MESSAGE
from app.video import OpenCVMediaPipeBackend, VideoUnreadable
from tests.helpers import signup


def _upload(client, headers, **options):
    return client.post("/uploads", headers=headers, data={"lift": "squat", **options},
                       files={"file": ("set.mp4", b"original video", "video/mp4")})


@pytest.mark.parametrize(("options", "expected"), [
    ({}, b"blurred video"),
    ({"blur_faces": "true"}, b"blurred video"),
    ({"blur_faces": "false"}, b"original video"),
])
def test_face_blur_upload_defaults_on_and_honors_opt_out(options, expected):
    calls = []

    def blur(src, dst):
        calls.append(Path(src).read_bytes())
        Path(dst).write_bytes(b"blurred video")

    services = build_test_services(blur_video=blur)
    with TestClient(create_app(services)) as client:
        headers, _ = signup(client)
        response = _upload(client, headers, **options)
    assert response.status_code == 201, response.text
    upload = services.repo.get_upload(response.json()["upload_id"])
    assert services.storage.objects[upload.video_path] == expected
    assert calls == ([b"original video"] if expected == b"blurred video" else [])
    assert services.repo.get_analysis(response.json()["analysis_id"]).status == "done"


def test_face_blur_failure_never_stores_or_analyzes_unblurred_video():
    paths = []

    def fail(src, dst):
        paths.extend((Path(src), Path(dst)))
        Path(dst).write_bytes(b"incomplete output")
        raise OSError("blur failed")

    services = build_test_services(blur_video=fail)
    with TestClient(create_app(services)) as client:
        headers, user = signup(client)
        response = _upload(client, headers)
    assert response.status_code == 422
    assert response.json()["detail"] == FACE_BLUR_MESSAGE
    assert services.storage.objects == {}
    assert services.repo.list_analyses_for_user(user) == []
    assert services.llm.calls == 0
    assert paths and not any(path.exists() for path in paths)


def test_pose_reads_unblurred_video_before_blur_and_coaching_reads_blurred_video():
    events = []

    class Video(FakeVideoBackend):
        def poses(self, path, *args, **kwargs):
            events.append(("poses", Path(path).read_bytes()))
            return super().poses(path, *args, **kwargs)

        def frame(self, path, index):
            events.append(("evidence", Path(path).read_bytes()))
            return super().frame(path, index)

    def blur(src, dst):
        events.append(("blur", Path(src).read_bytes()))
        Path(dst).write_bytes(b"blurred video")

    services = build_test_services(video=Video(), blur_video=blur)
    with TestClient(create_app(services)) as client:
        headers, _ = signup(client)
        response = _upload(client, headers)
        assert response.status_code == 201, response.text
        result = client.get(f"/analyses/{response.json()['analysis_id']}", headers=headers).json()
    # Pose estimation and blurring run at the same time, so their order isn't fixed; both read the original.
    assert sorted(events[:2]) == [("blur", b"original video"), ("poses", b"original video")]
    assert events[2:] and set(events[2:]) == {("evidence", b"blurred video")}
    assert result["rep_count"] == 5
    assert result["annotated_frame"] is not None


def test_pose_preparation_failure_does_not_save_the_video():
    services = build_test_services(video=FakeVideoBackend(fail_on_poses=True))
    with TestClient(create_app(services)) as client:
        headers, user = signup(client)
        response = _upload(client, headers)
    assert response.status_code == 422
    assert response.json()["detail"] == "We couldn't prepare this video for analysis. Please try again."
    assert services.storage.objects == {}
    assert services.repo.list_analyses_for_user(user) == []


def test_frame_matching_failure_does_not_save_or_send_the_video():
    class Video(FakeVideoBackend):
        def match_blurred_frames(self, path, poses):
            raise VideoUnreadable("frame mismatch")

    services = build_test_services(video=Video())
    with TestClient(create_app(services)) as client:
        headers, user = signup(client)
        response = _upload(client, headers)
    assert response.status_code == 422
    assert response.json()["detail"] == FACE_BLUR_MESSAGE
    assert services.storage.objects == {}
    assert services.repo.list_analyses_for_user(user) == []
    assert services.llm.calls == 0


def test_blurred_analysis_failure_requests_the_original_video(monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("analysis failed")

    def blur(src, dst):
        Path(dst).write_bytes(b"blurred video")

    monkeypatch.setattr("app.uploads.analyze_set", fail)
    services = build_test_services(blur_video=blur)
    with TestClient(create_app(services)) as client:
        headers, _ = signup(client)
        response = _upload(client, headers)
        assert response.status_code == 201, response.text
        url = f"/analyses/{response.json()['analysis_id']}"
        result = client.get(url, headers=headers).json()
        retry = client.post(url + "/retry", headers=headers)
    assert result["status"] == "failed"
    assert result["requires_reupload"] is True
    assert result["error"] == BLURRED_REUPLOAD_MESSAGE
    assert retry.status_code == 409
    assert retry.json()["detail"] == BLURRED_REUPLOAD_MESSAGE
    assert list(services.storage.objects.values()) == [b"blurred video"]


@pytest.mark.parametrize("difference", [None, "index", "timestamp", "size", "missing"])
def test_blurred_evidence_references_require_matching_frames(monkeypatch, difference):
    source = np.zeros((8, 12, 3), dtype=np.uint8)
    blurred = np.full_like(source, 30)
    poses = [PoseFrame(2, 0.1, None, FrameReference.from_image(source))]
    row = (3 if difference == "index" else 2,
           blurred[:4] if difference == "size" else blurred,
           0.2 if difference == "timestamp" else 0.1)
    backend = OpenCVMediaPipeBackend()
    monkeypatch.setattr(backend, "_frames", lambda path, stride: (f for f in (() if difference == "missing" else (row,))))

    if difference:
        with pytest.raises(VideoUnreadable):
            backend.match_blurred_frames("video.mp4", poses)
    else:
        [matched] = backend.match_blurred_frames("video.mp4", poses)
        assert (matched.index, matched.timestamp, matched.landmarks) == (2, 0.1, None)
        assert matched.source == FrameReference.from_image(blurred)
        assert poses[0].source == FrameReference.from_image(source)


def test_face_blur_masks_every_detection_and_clips_boxes_at_image_edges():
    class Detector:
        def setInputSize(self, size):
            assert size == (640, 60)

        def detect(self, image):
            return 1, np.array([[-5, -4, 28, 29], [565, 14, 30, 30]], dtype=np.float32)

    texture = ((np.indices((120, 1280)).sum(axis=0) % 2) * 255).astype(np.uint8)
    frame = np.repeat(texture[:, :, None], 3, axis=2)
    original = frame.copy()
    _blur_frame(frame, Detector())
    assert frame[0:45, 0:42].std() < 5
    assert frame[30:85, 1135:1185].std() < 5
    np.testing.assert_array_equal(frame[:, 200:1000], original[:, 200:1000])


def test_face_blur_keeps_variable_frame_timestamps_and_video_length(tmp_path):
    source = tmp_path / "source.mp4"
    blurred = tmp_path / "blurred.mp4"
    with av.open(str(source), "w") as writer:
        stream = writer.add_stream("libx264", rate=25)
        stream.width, stream.height, stream.pix_fmt = 96, 64, "yuv420p"
        stream.codec_context.time_base = Fraction(1, 1000)
        stream.options = {"bf": "0"}
        for pts in (0, 40, 120, 150, 240):
            frame = av.VideoFrame.from_ndarray(np.zeros((64, 96, 3), dtype=np.uint8), format="bgr24")
            frame.pts, frame.time_base = pts, Fraction(1, 1000)
            writer.mux(stream.encode(frame))
        writer.mux(stream.encode())

    blur_faces_in_video(str(source), str(blurred))

    def timing(path):
        with av.open(str(path)) as video:
            stream = video.streams.video[0]
            times = [frame.pts * frame.time_base for frame in video.decode(stream)]
            return times, stream.duration * stream.time_base

    assert timing(source) == timing(blurred)


def test_face_blur_keeps_frames_with_the_same_presentation_timestamp(tmp_path):
    source = tmp_path / "repeated-timestamp.mp4"
    blurred = tmp_path / "blurred.mp4"
    time_base = Fraction(1, 12288)
    times = [512 * index for index in range(60)]
    times[49] = times[48]
    with av.open(str(source), "w") as writer:
        stream = writer.add_stream("libx264", rate=24)
        stream.width, stream.height, stream.pix_fmt = 96, 64, "yuv420p"
        stream.time_base = stream.codec_context.time_base = time_base
        stream.options = {"bf": "0"}
        decode_times = iter(range(-1024, times[-1], 512))

        def mux(packets):
            for packet in packets:
                packet.dts = next(decode_times)
                packet.duration = 512
                writer.mux(packet)

        for timestamp in times:
            frame = av.VideoFrame.from_ndarray(np.zeros((64, 96, 3), dtype=np.uint8), format="bgr24")
            frame.pts, frame.time_base = timestamp, time_base
            mux(stream.encode(frame))
        mux(stream.encode())

    blur_faces_in_video(str(source), str(blurred))

    with av.open(str(blurred)) as video:
        stream = video.streams.video[0]
        assert [frame.pts * frame.time_base for frame in video.decode(stream)] == [pts * time_base for pts in times]
        assert stream.duration * stream.time_base == len(times) * 512 * time_base
