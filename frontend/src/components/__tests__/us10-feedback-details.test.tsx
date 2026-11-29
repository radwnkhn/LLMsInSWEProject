import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ResultsView } from "@/components/ResultsView";
import { passedResult } from "@/test/fixtures";

const noop = async () => {};
afterEach(() => vi.restoreAllMocks());

describe("US-10 detailed feedback from one set", () => {
  it("groups a reviewed observation, correction, cue and limitations without a duplicate paragraph", () => {
    const base = passedResult();
    render(<ResultsView result={{ ...base,
      top_fix: { ...base.top_fix!, observation: "The torso tipped forward during the rise.",
        corrections: ["Keep your torso steadier as you stand."] },
      explanation: "The torso tipped forward during the rise.",
      not_measured: [{ check: "knee_cave", name: "Knee tracking", reason: "needs a front view" }],
    }} onFeedback={noop} />);
    expect(screen.getByText("Top correction")).toBeVisible();
    expect(screen.getByText("What we observed")).toBeVisible();
    expect(screen.getByText("What to change")).toBeVisible();
    expect(screen.getByText("Next-set cue")).toBeVisible();
    expect(screen.getByText("Analysis limitations")).toBeVisible();
    expect(screen.getAllByText("The torso tipped forward during the rise.")).toHaveLength(1);
    expect(screen.getByText("Keep your torso steadier as you stand.")).toBeVisible();
  });

  it("us10_other_validated_findings_are_visible_without_opening_a_second_video", () => {
    render(<ResultsView result={passedResult()} onFeedback={noop} />);
    expect(within(screen.getByRole("region", { name: "Other feedback" })).getByText("Bar drifts forward and back"))
      .toBeVisible();
    expect(screen.getAllByLabelText("Cue for your next set")).toHaveLength(1);
  });

  it("us10_the_validated_explanation_is_visible_even_when_no_top_fault_is_reported", () => {
    render(<ResultsView result={passedResult({ top_fix: null, cue: null, other_faults: [], no_major_issues: true,
      explanation: "Your measured reps stayed consistent throughout this set." })} onFeedback={noop} />);
    expect(within(screen.getByRole("region", { name: "Set feedback" }))
      .getByText("Your measured reps stayed consistent throughout this set.")).toBeVisible();
  });

  it("us10_reps_show_plain_measurement_labels_values_and_missing_data", () => {
    render(<ResultsView result={passedResult({
      measurement_columns: [{ metric: "knee_angle_min_deg", label: "Knee angle", unit: "°" }],
      measurements: [
        { rep: 1, start_time: 0, end_time: 1, metrics: { knee_angle_min_deg: 83.5 }, depth_reached: true },
        { rep: 2, start_time: 1, end_time: 2, metrics: { knee_angle_min_deg: null }, depth_reached: null },
      ],
    })} onFeedback={noop} />);
    const table = screen.getByRole("table", { name: "Rep measurements" });
    expect(within(table).getByRole("columnheader", { name: "Knee angle (°)" })).toBeVisible();
    expect(within(table).getByText("83.5°")).toBeVisible();
    expect(within(table).getByText("Not measured")).toBeVisible();
  });

  it("us11_the_video_has_a_visible_pose_layer_that_can_be_switched_off", async () => {
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({
      clearRect: vi.fn(), beginPath: vi.fn(), moveTo: vi.fn(), lineTo: vi.fn(), stroke: vi.fn(), arc: vi.fn(), fill: vi.fn(),
    } as unknown as CanvasRenderingContext2D);
    const { container } = render(<ResultsView result={passedResult({ pose_overlay: {
      joint_names: ["left_shoulder", "right_shoulder"], connections: [[0, 1]],
      frames: [{ time: 0, points: [[0.25, 0.5, 0.9], [0.75, 0.5, 0.9]] }],
    } })} onFeedback={noop} />);
    const video = container.querySelector("video")!;
    Object.defineProperties(video, { videoWidth: { value: 640 }, videoHeight: { value: 360 } });
    fireEvent.loadedMetadata(video);
    expect(screen.getByRole("img", { name: "Pose skeleton overlay" })).toBeVisible();
    expect(screen.getByRole("checkbox", { name: "Show pose overlay" })).toBeChecked();
    await userEvent.click(screen.getByRole("checkbox", { name: "Show pose overlay" }));
    expect(screen.queryByRole("img", { name: "Pose skeleton overlay" })).not.toBeInTheDocument();
  });
});
