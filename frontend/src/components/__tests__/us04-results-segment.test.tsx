import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { ResultsView } from "@/components/ResultsView";
import { passedResult } from "@/test/fixtures";

const noop = async () => {};
const range = { start_time: 2, end_time: 8 };

beforeEach(() => {
  vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue();
  vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => {});
});
afterEach(() => { vi.restoreAllMocks(); });

function renderTrimmed() {
  render(<ResultsView result={passedResult({ analysis_range: range })} onFeedback={noop} />);
  const video = screen.getByRole("region", { name: "Your video" }).querySelector("video")!;
  fireEvent.loadedMetadata(video);
  return video;
}

it("us04_results_video_opens_at_the_start_of_the_analyzed_segment", () => {
  expect(renderTrimmed().currentTime).toBe(2);
});

it("us04_results_video_stops_at_the_end_of_the_analyzed_segment", () => {
  const video = renderTrimmed();
  video.currentTime = 8.2;
  fireEvent.timeUpdate(video);
  expect(video.pause).toHaveBeenCalled();
  expect(video.currentTime).toBe(8);
});

it("us04_results_video_replays_the_segment_instead_of_the_rest_of_the_video", () => {
  const video = renderTrimmed();
  video.currentTime = 8;
  fireEvent.play(video);
  expect(video.currentTime).toBe(2);
});

it("us04_results_video_seeking_outside_the_segment_is_clamped", () => {
  const video = renderTrimmed();
  video.currentTime = 0.5;
  fireEvent.seeked(video);
  expect(video.currentTime).toBe(2);
  video.currentTime = 9.5;
  fireEvent.seeked(video);
  expect(video.currentTime).toBe(8);
});

it("us04_untrimmed_results_video_plays_freely", () => {
  render(<ResultsView result={passedResult({ analysis_range: null })} onFeedback={noop} />);
  const video = screen.getByRole("region", { name: "Your video" }).querySelector("video")!;
  fireEvent.loadedMetadata(video);
  video.currentTime = 9.5;
  fireEvent.timeUpdate(video);
  fireEvent.seeked(video);
  expect(video.currentTime).toBe(9.5);
  expect(video.pause).not.toHaveBeenCalled();
});

it("us20_compare_link_appears_at_the_top_of_the_results", () => {
  render(<ResultsView result={passedResult()} onFeedback={noop} />);
  const compare = screen.getByRole("link", { name: "Compare with a past upload (optional)" });
  const topFix = screen.getByRole("heading", { name: "Top fix" });
  expect(compare.compareDocumentPosition(topFix) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(compare.closest("header")).not.toBeNull();
});
