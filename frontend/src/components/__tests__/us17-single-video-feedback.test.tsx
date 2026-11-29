import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { HistoryList } from "@/components/HistoryList";
import type { HistoryItem } from "@/lib/types";

const first: HistoryItem = {
  analysis_id: "first-analysis", upload_id: "first-upload", created_at: "2026-11-12T12:00:00Z",
  lift: "squat", lift_label: "Squat", rep_count: 5, top_fix_title: "Hips rise before your shoulders",
  status: "done", final_status: "passed_first_try", status_label: "Analyzed",
};
const second: HistoryItem = {
  ...first, analysis_id: "second-analysis", upload_id: "second-upload", created_at: "2026-11-12T13:00:00Z",
};

describe("US-17 individual feedback in history", () => {
  it("us17_one_upload_has_a_direct_view_feedback_action_without_comparison_controls", () => {
    render(<HistoryList items={[first]} />);
    expect(screen.getByRole("link", { name: /View feedback/ })).toHaveAttribute("href", "/results/first-analysis");
    expect(screen.getByText("Hips rise before your shoulders")).toBeInTheDocument();
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
    expect(screen.queryByText(/Select two/)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Compare/ })).not.toBeInTheDocument();
  });

  it("us17_multiple_uploads_still_open_individually_before_comparison_is_requested", () => {
    render(<HistoryList items={[first, second]} />);
    expect(screen.getAllByRole("link", { name: /View feedback/ }).map((link) => link.getAttribute("href")))
      .toEqual(["/results/first-analysis", "/results/second-analysis"]);
    expect(screen.getByRole("button", { name: "Compare uploads" })).toBeEnabled();
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
    expect(screen.queryByText(/Select two/)).not.toBeInTheDocument();
  });

  it("us17_comparison_is_opt_in_and_cancel_clears_the_selection", async () => {
    render(<HistoryList items={[first, second]} />);
    await userEvent.click(screen.getByRole("button", { name: "Compare uploads" }));
    const choices = screen.getAllByRole("checkbox");
    await userEvent.click(choices[0]);
    await userEvent.click(choices[1]);
    expect(screen.getByRole("link", { name: "Compare selected uploads" }))
      .toHaveAttribute("href", "/compare?first=first-analysis&second=second-analysis");
    expect(screen.getAllByRole("link", { name: /View feedback/ })).toHaveLength(2);
    await userEvent.click(screen.getByRole("button", { name: "Cancel comparison" }));
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Compare selected uploads" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Compare uploads" }));
    for (const choice of screen.getAllByRole("checkbox")) expect(choice).not.toBeChecked();
    expect(screen.getByRole("button", { name: "Compare selected uploads" })).toBeDisabled();
  });

  it("us17_pending_and_failed_uploads_have_individual_progress_or_analysis_actions", () => {
    render(<HistoryList items={[
      { ...first, status: "processing", final_status: null, status_label: "Measuring" },
      { ...second, status: "failed", final_status: null, status_label: "Failed" },
    ]} />);
    expect(screen.getByRole("link", { name: /View progress/ })).toHaveAttribute("href", "/results/first-analysis");
    expect(screen.getByRole("link", { name: /View analysis/ })).toHaveAttribute("href", "/results/second-analysis");
    expect(screen.queryByRole("button", { name: /Compare/ })).not.toBeInTheDocument();
  });
});
