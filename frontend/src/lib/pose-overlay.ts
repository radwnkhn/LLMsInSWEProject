import type { PoseOverlay, PosePoint } from "@/lib/types";

/** The video and landmarks share the stored clip's timeline. Do not hold stale poses through gaps. */
export function posePointsAt(overlay: PoseOverlay, time: number): PosePoint[] | null {
  const frames = overlay.frames;
  if (!Number.isFinite(time) || !frames.length || time < frames[0].time) return null;
  let lo = 0, hi = frames.length;
  while (lo < hi) {
    const mid = (lo + hi) >>> 1;
    if (frames[mid].time <= time) lo = mid + 1;
    else hi = mid;
  }
  const previous = frames[lo - 1];
  if (!previous || time - previous.time > 0.15) return null;
  const next = frames[lo];
  if (time === previous.time) return previous.points;
  if (!next || next.time - previous.time > 0.15) return time - previous.time <= 0.04 ? previous.points : null;
  const ratio = (time - previous.time) / (next.time - previous.time);
  return previous.points.map((point, index) => {
    const following = next.points[index];
    return point && following && Math.hypot(following[0] - point[0], following[1] - point[1]) <= 0.3
      ? [point[0] + (following[0] - point[0]) * ratio,
      point[1] + (following[1] - point[1]) * ratio, Math.min(point[2], following[2])] : null;
  });
}

export function drawPose(ctx: CanvasRenderingContext2D, overlay: PoseOverlay, time: number, width: number, height: number,
  videoWidth = width, videoHeight = height) {
  ctx.clearRect(0, 0, width, height);
  if (width <= 0 || height <= 0 || videoWidth <= 0 || videoHeight <= 0) return;
  if (overlay.frame_size) {
    const [sourceWidth, sourceHeight] = overlay.frame_size;
    if (sourceWidth <= 0 || sourceHeight <= 0 || Math.abs(sourceWidth * videoHeight / (sourceHeight * videoWidth) - 1) > 0.02) return;
  }
  const scale = Math.min(width / videoWidth, height / videoHeight);
  const contentWidth = videoWidth * scale, contentHeight = videoHeight * scale;
  const left = (width - contentWidth) / 2, top = (height - contentHeight) / 2;
  const points = posePointsAt(overlay, time)?.map((point) => point && point.every(Number.isFinite)
    && point[0] >= 0 && point[0] <= 1 && point[1] >= 0 && point[1] <= 1 && point[2] >= 0.5
    ? [left + point[0] * contentWidth, top + point[1] * contentHeight] : null);
  if (!points) return;
  ctx.strokeStyle = "#facc15";
  ctx.lineWidth = Math.max(2, width / 180);
  ctx.lineCap = "round";
  for (const [a, b] of overlay.connections) {
    const from = points[a], to = points[b];
    if (!from || !to) continue;
    ctx.beginPath();
    ctx.moveTo(from[0], from[1]);
    ctx.lineTo(to[0], to[1]);
    ctx.stroke();
  }
  ctx.fillStyle = "#ffffff";
  ctx.strokeStyle = "#18181b";
  ctx.lineWidth = Math.max(1, width / 500);
  for (const point of points) {
    if (!point) continue;
    ctx.beginPath();
    ctx.arc(point[0], point[1], Math.max(3, width / 160), 0, 2 * Math.PI);
    ctx.fill();
    ctx.stroke();
  }
}
