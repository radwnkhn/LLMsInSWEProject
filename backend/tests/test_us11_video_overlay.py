"""US-11: the measured pose can be shown over its own video, including after reopening."""
import math

from app.pose import Landmark, PoseFrame
from tests.helpers import signup, upload_ok


def overlay(frames):
    from app.overlay import build_pose_overlay
    return build_pose_overlay(frames)


def marks():
    return {"left_shoulder": Landmark(0.1234567, 0.25, 0.95),
            "right_shoulder": Landmark(0.7, 0.25, 0.9), "left_hip": Landmark(0.3, 0.6, 0.9)}


def test_us11_overlay_contains_joint_points_connected_by_named_body_parts():
    result = overlay([PoseFrame(0, 0, marks())])
    left = result["joint_names"].index("left_shoulder")
    right = result["joint_names"].index("right_shoulder")
    assert [left, right] in result["connections"] or [right, left] in result["connections"]
    assert result["frames"][0]["points"][left] == [0.1235, 0.25, 0.95]
    assert result["frames"][0]["time"] == 0


def test_us11_overlay_is_sampled_at_ten_fps_and_bounded_for_a_sixty_second_clip():
    frames = [PoseFrame(i, i / 30, marks()) for i in range(1800)]
    result = overlay(frames)
    assert 590 <= len(result["frames"]) <= 601
    assert result["frames"][0]["time"] == 0
    assert result["frames"][-1]["time"] >= 59.8
    assert all(b["time"] - a["time"] >= 0.09 for a, b in zip(result["frames"], result["frames"][1:]))


def test_us11_overlay_does_not_draw_uncertain_invalid_or_out_of_frame_joints():
    points = {**marks(), "left_elbow": Landmark(0.2, 0.3, 0.1),
              "left_wrist": Landmark(math.nan, 0.3, 0.99), "right_wrist": Landmark(1.2, 0.5, 0.99)}
    result = overlay([PoseFrame(0, 0, points)])
    for joint in ("left_elbow", "left_wrist", "right_wrist"):
        assert result["frames"][0]["points"][result["joint_names"].index(joint)] is None


def test_us11_missing_person_frames_are_kept_to_clear_the_previous_skeleton():
    result = overlay([PoseFrame(0, 0, marks()), PoseFrame(3, 0.1, None), PoseFrame(6, 0.2, marks())])
    assert result["frames"][1]["time"] == 0.1
    assert all(point is None for point in result["frames"][1]["points"])


def test_us11_no_detected_pose_means_no_overlay():
    assert overlay([PoseFrame(0, 0, None)]) is None
    assert overlay([]) is None


def test_us11_one_upload_saves_its_overlay_and_reopens_with_the_same_points(client, services):
    headers, _ = signup(client)
    aid = upload_ok(client, headers)
    result = client.get(f"/analyses/{aid}", headers=headers).json()
    assert result["pose_overlay"]["frames"]
    assert result["pose_overlay"] == services.repo.get_analysis(aid).result["pose_overlay"]
    assert client.get(f"/analyses/{aid}", headers=headers).json()["pose_overlay"] == result["pose_overlay"]
    assert len(client.get("/history", headers=headers).json()["items"]) == 1


def test_us11_overlay_remains_private_to_the_video_owner(client):
    owner, _ = signup(client, "overlay-owner@virginia.edu")
    other, _ = signup(client, "overlay-other@virginia.edu")
    aid = upload_ok(client, owner)
    assert client.get(f"/analyses/{aid}", headers=other).status_code == 404
    assert client.get(f"/analyses/{aid}", headers=owner).json()["pose_overlay"]["frames"]
