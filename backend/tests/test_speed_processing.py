"""Faster feedback after upload: the same results, with less waiting.

- Pose estimation and face blurring both read the unblurred video and don't depend on each other, so they run at
  the same time. Which step failed (and its message) is reported exactly as before.
- The background job reuses the video the upload already has on disk instead of downloading it back from storage.
  A retry, which has no local copy, still downloads it.
"""
import threading
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.pose import _to_mp_image
from app.privacy import FACE_BLUR_MESSAGE
from app.services import build_test_services
from app.testing.fakes import FakeVideoBackend
from tests.helpers import signup

PREPARE_MESSAGE = "We couldn't prepare this video for analysis. Please try again."


def _upload(client, headers, **options):
    return client.post("/uploads", headers=headers, data={"lift": "squat", **options},
                       files={"file": ("set.mp4", b"original video", "video/mp4")})


def _blur(src, dst):
    Path(dst).write_bytes(b"blurred video")


# ---- pose estimation and face blurring overlap ----

def test_speed_pose_estimation_and_face_blur_run_at_the_same_time():
    pose_running, blur_running = threading.Event(), threading.Event()
    overlap = {}

    class Video(FakeVideoBackend):
        def poses(self, path, *args, **kwargs):
            pose_running.set()
            overlap["blur seen by pose"] = blur_running.wait(5)
            return super().poses(path, *args, **kwargs)

    def blur(src, dst):
        blur_running.set()
        overlap["pose seen by blur"] = pose_running.wait(5)
        _blur(src, dst)

    services = build_test_services(video=Video(), blur_video=blur)
    with TestClient(create_app(services)) as client:
        headers, _ = signup(client)
        response = _upload(client, headers)
    assert response.status_code == 201, response.text
    assert overlap == {"blur seen by pose": True, "pose seen by blur": True}
    assert services.repo.get_analysis(response.json()["analysis_id"]).status == "done"


def test_speed_pose_failure_is_reported_first_even_when_blur_also_fails():
    paths = []

    def fail(src, dst):
        paths.extend((Path(src), Path(dst)))
        Path(dst).write_bytes(b"incomplete output")
        raise OSError("blur failed")

    services = build_test_services(video=FakeVideoBackend(fail_on_poses=True), blur_video=fail)
    with TestClient(create_app(services)) as client:
        headers, user = signup(client)
        response = _upload(client, headers)
    assert response.status_code == 422
    assert response.json()["detail"] == PREPARE_MESSAGE
    assert services.storage.objects == {}
    assert services.repo.list_analyses_for_user(user) == []
    assert paths and not any(path.exists() for path in paths)


def test_speed_blur_failure_is_reported_when_pose_succeeds():
    def fail(src, dst):
        raise OSError("blur failed")

    services = build_test_services(blur_video=fail)
    with TestClient(create_app(services)) as client:
        headers, user = signup(client)
        response = _upload(client, headers)
    assert response.status_code == 422
    assert response.json()["detail"] == FACE_BLUR_MESSAGE
    assert services.storage.objects == {}
    assert services.repo.list_analyses_for_user(user) == []


# ---- the background job reuses the local video ----

@pytest.mark.parametrize("options", [{}, {"blur_faces": "false"}])
def test_speed_background_job_reuses_the_uploaded_file_instead_of_downloading_it(options):
    evidence = []

    class Video(FakeVideoBackend):
        def frame(self, path, index):
            evidence.append((Path(path), Path(path).read_bytes()))
            return super().frame(path, index)

    services = build_test_services(video=Video(), blur_video=_blur)
    downloads = []
    original_download = services.storage.download
    services.storage.download = lambda path: downloads.append(path) or original_download(path)
    with TestClient(create_app(services)) as client:
        headers, _ = signup(client)
        response = _upload(client, headers, **options)
        assert response.status_code == 201, response.text
        result = client.get(f"/analyses/{response.json()['analysis_id']}", headers=headers).json()
    stored = services.repo.get_upload(response.json()["upload_id"]).video_path
    assert result["status"] == "done" and result["annotated_frame"] is not None
    assert downloads == []
    # Evidence frames come from exactly the bytes that were stored, and the local copy is cleaned up afterwards.
    assert evidence and {content for _, content in evidence} == {services.storage.objects[stored]}
    assert not any(path.exists() for path, _ in evidence)


def test_speed_retry_without_a_local_copy_still_downloads_the_stored_video(monkeypatch):
    import app.uploads

    real_analyze, runs = app.uploads.analyze_set, []

    def fail_first_run(*args, **kwargs):
        runs.append(1)
        if len(runs) == 1:
            raise RuntimeError("analysis failed")
        return real_analyze(*args, **kwargs)

    monkeypatch.setattr("app.uploads.analyze_set", fail_first_run)
    services = build_test_services(blur_video=_blur)
    downloads = []
    original_download = services.storage.download
    services.storage.download = lambda path: downloads.append(path) or original_download(path)
    with TestClient(create_app(services)) as client:
        headers, _ = signup(client)
        response = _upload(client, headers, blur_faces="false")
        retry = client.post(f"/analyses/{response.json()['analysis_id']}/retry", headers=headers)
        assert retry.status_code == 202, retry.text
        result = client.get(f"/analyses/{retry.json()['analysis_id']}", headers=headers).json()
    assert result["status"] == "done"
    assert downloads == [services.repo.get_upload(response.json()["upload_id"]).video_path]


def test_speed_local_copy_is_removed_when_the_background_job_fails(monkeypatch):
    seen = []

    def fail(frames, *args, frame_loader=None, **kwargs):
        raise RuntimeError("analysis failed")

    class Video(FakeVideoBackend):
        def poses(self, path, *args, **kwargs):
            seen.append(Path(path))
            return super().poses(path, *args, **kwargs)

    monkeypatch.setattr("app.uploads.analyze_set", fail)
    services = build_test_services(video=Video(), blur_video=_blur)
    with TestClient(create_app(services)) as client:
        headers, _ = signup(client)
        response = _upload(client, headers, blur_faces="false")
        result = client.get(f"/analyses/{response.json()['analysis_id']}", headers=headers).json()
    assert result["status"] == "failed"
    assert seen and not any(path.exists() for path in seen)


# ---- frame conversion for MediaPipe ----

def test_speed_mediapipe_frames_get_the_same_rgb_pixels():
    bgr = np.random.default_rng(7).integers(0, 256, size=(37, 53, 3), dtype=np.uint8)
    image = _to_mp_image(bgr)
    assert np.array_equal(image.numpy_view(), bgr[:, :, ::-1])
