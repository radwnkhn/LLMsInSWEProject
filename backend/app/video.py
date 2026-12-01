"""Reading uploaded videos with OpenCV and running pose estimation on them."""
from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass, replace
import math
from typing import Iterator, Protocol

import cv2
import numpy as np

from app.pose import FrameReference, MediaPipePoseEstimator, PoseFrame

TARGET_FPS = 30          # pose estimation runs on at most ~30 frames per second
MAX_POSE_WIDTH = 640     # frames are downscaled before pose estimation


class VideoUnreadable(Exception):
    pass


@dataclass(frozen=True)
class VideoInfo:
    duration: float
    fps: float
    frame_count: int
    width: int
    height: int


class VideoBackend(Protocol):
    def probe(self, path: str) -> VideoInfo: ...
    def poses(self, path: str, info: VideoInfo, filename: str, *, start_time: float = 0,
              end_time: float | None = None) -> list[PoseFrame]: ...
    def match_blurred_frames(self, path: str, poses: list[PoseFrame]) -> list[PoseFrame]: ...
    def frame(self, path: str, index: int) -> np.ndarray: ...


def _capture(path: str):
    cap = cv2.VideoCapture(path)
    cap.set(cv2.CAP_PROP_ORIENTATION_AUTO, 1)
    return cap


def probe_video(path: str) -> VideoInfo:
    cap = _capture(path)
    try:
        if not cap.isOpened():
            raise VideoUnreadable(path)
        fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
        count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        if not math.isfinite(fps) or fps <= 0 or count <= 0:
            raise VideoUnreadable(path)
        return VideoInfo(duration=count / fps, fps=fps, frame_count=count,
                         width=int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), height=int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))
    finally:
        cap.release()


def _resize(image: np.ndarray) -> np.ndarray:
    h, w = image.shape[:2]
    return cv2.resize(image, (MAX_POSE_WIDTH, int(h * MAX_POSE_WIDTH / w))) if w > MAX_POSE_WIDTH else image


class OpenCVMediaPipeBackend:
    def __init__(self, estimator: MediaPipePoseEstimator | None = None, model_path: str | None = None):
        self.model_path = model_path
        self.estimator = estimator

    def probe(self, path: str) -> VideoInfo:
        return probe_video(path)

    def _frames(self, path: str, stride: int) -> Iterator[tuple[int, np.ndarray, float]]:
        cap = _capture(path)
        try:
            i = 0
            while True:
                ok, image = cap.read()
                if not ok:
                    break
                if i % stride == 0:
                    yield i, image, cap.get(cv2.CAP_PROP_POS_MSEC) / 1000
                i += 1
        finally:
            cap.release()

    def poses(self, path: str, info: VideoInfo, filename: str, *, start_time: float = 0,
              end_time: float | None = None) -> list[PoseFrame]:
        stride = max(1, math.ceil(info.fps / TARGET_FPS))
        indices = []
        timestamps = []
        sources = []

        def selected_images():
            # Stream decoded images: don't retain an entire full-resolution clip in memory.
            for decoded in self._frames(path, stride):
                idx, image = decoded[:2]
                # Source presentation times also handle variable-frame-rate phone videos.
                timestamp = decoded[2] if len(decoded) > 2 else idx / info.fps
                if not math.isfinite(timestamp) or timestamp < 0:
                    raise VideoUnreadable("Video timestamps could not be read")
                if end_time is not None and timestamp >= end_time:
                    break
                if timestamp >= start_time:
                    if timestamps and timestamp - timestamps[-1] < 1 / TARGET_FPS - 1e-6:
                        continue
                    indices.append(idx)
                    timestamps.append(timestamp)
                    sources.append(FrameReference.from_image(image))
                    yield _resize(image)

        # A fresh landmarker per video: VIDEO mode needs increasing timestamps.
        estimator = self.estimator or MediaPipePoseEstimator(model_path=self.model_path)
        images = selected_images()
        poses = (estimator.estimate(images, fps=info.fps / stride, timestamps=timestamps)
                 if isinstance(estimator, MediaPipePoseEstimator) else estimator.estimate(images, fps=info.fps / stride))
        if len(indices) != len(poses):
            raise VideoUnreadable("Pose extraction returned a different number of frames")
        # Report original frame numbers and times so frames can be looked up again later.
        return [replace(pose, index=index, timestamp=time, source=source)
                for index, time, source, pose in zip(indices, timestamps, sources, poses)]

    def match_blurred_frames(self, path: str, poses: list[PoseFrame]) -> list[PoseFrame]:
        """Keep the measured poses and link each to the corresponding blurred image."""
        if not poses:
            return []
        aligned = []
        with closing(self._frames(path, 1)) as frames:
            for index, image, timestamp in frames:
                pose = poses[len(aligned)]
                if index < pose.index:
                    continue
                if (index != pose.index
                        or not math.isclose(timestamp, pose.timestamp, rel_tol=0, abs_tol=1e-6)
                        or pose.source is None
                        or image.shape[:2] != (pose.source.height, pose.source.width)):
                    raise VideoUnreadable("The blurred video does not match the measured frames")
                aligned.append(replace(pose, source=FrameReference.from_image(image)))
                if len(aligned) == len(poses):
                    return aligned
        raise VideoUnreadable("The blurred video is missing measured frames")

    def frame(self, path: str, index: int) -> np.ndarray:
        cap = _capture(path)
        try:
            if index < 0 or not cap.set(cv2.CAP_PROP_POS_FRAMES, index):
                raise VideoUnreadable(f"frame {index}")
            ok, image = cap.read()
            if not ok or image is None or cap.get(cv2.CAP_PROP_POS_FRAMES) != index + 1:
                raise VideoUnreadable(f"frame {index}")
            return image
        finally:
            cap.release()
