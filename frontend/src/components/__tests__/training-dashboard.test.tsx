import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import DashboardPage from "@/app/dashboard/page";
import { api } from "@/lib/api";
import type { HistoryItem } from "@/lib/types";

vi.mock("next/navigation", () => {
  const router = { replace: vi.fn() };
  return { useRouter: () => router };
});
vi.mock("@/lib/api", () => ({ api: { history: vi.fn() } }));

const completed: HistoryItem = {
  analysis_id: "latest",
  upload_id: "first-set",
  created_at: "2026-11-03T15:04:05Z",
  lift: "squat",
  lift_label: "Squat",
  rep_count: 5,
  top_fix_title: null,
  status: "done",
  final_status: "passed_first_try",
  status_label: "Analyzed",
};

describe("Training dashboard", () => {
  it("uses the latest analysis per upload and sums only reported counts", async () => {
    vi.mocked(api.history).mockResolvedValue({ items: [
      completed,
      { ...completed, analysis_id: "limited", upload_id: "second-set", lift: "deadlift", lift_label: "Deadlift",
        rep_count: 0, final_status: "unanalyzable", status_label: "Couldn't analyze" },
      { ...completed, analysis_id: "old-retry", rep_count: 8 },
    ] });
    render(<DashboardPage />);

    const recent = await screen.findByRole("region", { name: "Recent sets" });
    const list = within(recent).getByRole("list");
    expect(within(list).getAllByRole("link").map((item) => item.getAttribute("href")))
      .toEqual(["/results/latest", "/results/limited"]);
    expect(screen.getByText("Sets logged").parentElement).toHaveTextContent("2");
    expect(screen.getByText("Reps reported").parentElement).toHaveTextContent("5");
    expect(screen.queryByText("0 reps")).not.toBeInTheDocument();
  });

  it("uses an empty state for an account without uploads", async () => {
    vi.mocked(api.history).mockResolvedValue({ items: [] });
    render(<DashboardPage />);
    expect(await screen.findByText("Your first analyzed set will appear here.")).toBeVisible();
    expect(screen.queryByText("Reps reported")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "New analysis" })).toHaveAttribute("href", "/upload");
  });
});
