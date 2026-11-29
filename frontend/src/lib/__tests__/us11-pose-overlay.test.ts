import { describe, expect, it, vi } from "vitest";

const overlay = {
  joint_names: ["left_shoulder", "right_shoulder"], connections: [[0, 1]] as [number, number][],
  frames: [
    { time: 0, points: [[0.25, 0.5, 0.9], [0.75, 0.5, 0.9]] as [number, number, number][] },
    { time: 0.1, points: [[0.5, 0.5, 0.9], [0.8, 0.5, 0.9]] as [number, number, number][] },
  ],
};

describe("US-11 synchronized pose rendering", () => {
  it("us11_overlay_interpolates_positions_between_adjacent_sampled_frames", async () => {
    const { posePointsAt } = await import("@/lib/pose-overlay");
    expect(posePointsAt(overlay, 0.05)![0]![0]).toBeCloseTo(0.375);
  });

  it("us11_overlay_clears_outside_the_measured_timeline_and_across_missing_people", async () => {
    const { posePointsAt } = await import("@/lib/pose-overlay");
    expect(posePointsAt(overlay, 0.5)).toBeNull();
    expect(posePointsAt(overlay, -1)).toBeNull();
    const gap = { ...overlay, frames: [overlay.frames[0], { time: 0.1, points: [null, null] }] };
    expect(posePointsAt(gap, 0.1)).toEqual([null, null]);
  });

  it("us11_rendering_scales_points_to_the_video_and_draws_both_lines_and_joints", async () => {
    const { drawPose } = await import("@/lib/pose-overlay");
    const ctx = { clearRect: vi.fn(), beginPath: vi.fn(), moveTo: vi.fn(), lineTo: vi.fn(), stroke: vi.fn(),
      arc: vi.fn(), fill: vi.fn() };
    drawPose(ctx as unknown as CanvasRenderingContext2D, overlay, 0, 640, 360);
    expect(ctx.moveTo).toHaveBeenCalledWith(160, 180);
    expect(ctx.lineTo).toHaveBeenCalledWith(480, 180);
    expect(ctx.arc).toHaveBeenCalledTimes(2);
    expect(ctx.stroke).toHaveBeenCalled();
    expect(ctx.fill).toHaveBeenCalled();
    drawPose(ctx as unknown as CanvasRenderingContext2D, overlay, 2, 640, 360);
    expect(ctx.clearRect).toHaveBeenLastCalledWith(0, 0, 640, 360);
    expect(ctx.arc).toHaveBeenCalledTimes(2);
  });

  it("uses the letterboxed video area and rejects a mismatched orientation", async () => {
    const { drawPose } = await import("@/lib/pose-overlay");
    const ctx = { clearRect: vi.fn(), beginPath: vi.fn(), moveTo: vi.fn(), lineTo: vi.fn(), stroke: vi.fn(),
      arc: vi.fn(), fill: vi.fn() };
    const canvas = ctx as unknown as CanvasRenderingContext2D;
    const portrait = { ...overlay, frame_size: [360, 640] as [number, number] };
    drawPose(canvas, portrait, 0, 600, 400, 360, 640);
    expect(ctx.moveTo).toHaveBeenCalledWith(243.75, 200);
    expect(ctx.lineTo).toHaveBeenCalledWith(356.25, 200);
    ctx.moveTo.mockClear();
    drawPose(canvas, portrait, 0, 600, 400, 640, 360);
    expect(ctx.moveTo).not.toHaveBeenCalled();
    expect(ctx.clearRect).toHaveBeenLastCalledWith(0, 0, 600, 400);
  });

  it("does not carry a sampled pose across a tracking gap", async () => {
    const { posePointsAt } = await import("@/lib/pose-overlay");
    const gap = { ...overlay, frames: [overlay.frames[0], { ...overlay.frames[1], time: 0.4 }] };
    expect(posePointsAt(gap, 0.09)).toBeNull();
  });
});
