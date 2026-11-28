import { expect, test } from "@playwright/test";

import { signUp, uploadSet } from "./helpers";

test("us17_one_video_produces_feedback_that_reopens_directly_from_history", async ({ page }, testInfo) => {
  await signUp(page);
  let uploads = 0;
  page.on("request", (request) => {
    if (request.method() === "POST" && new URL(request.url()).pathname === "/uploads") uploads++;
  });
  await uploadSet(page);
  const resultUrl = page.url();
  await expect(page.getByRole("heading", { name: "Top fix" })).toBeVisible();
  await expect(page.getByLabel("Cue for your next set")).toBeVisible();
  await expect(page.getByRole("region", { name: "Rep by rep" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Set feedback" })).toBeVisible();
  await expect(page.getByRole("table", { name: "Rep measurements" })).toBeVisible();
  const skeleton = page.getByRole("img", { name: "Pose skeleton overlay" });
  await expect(skeleton).toBeVisible();
  await expect(page.getByRole("checkbox", { name: "Show pose overlay" })).toBeChecked();
  await expect.poll(() => skeleton.evaluate((canvas: HTMLCanvasElement) => {
    const pixels = canvas.getContext("2d")!.getImageData(0, 0, canvas.width, canvas.height).data;
    return pixels.some((value, index) => index % 4 === 3 && value > 0);
  })).toBe(true);
  const firstPose = await skeleton.evaluate((canvas: HTMLCanvasElement) => canvas.toDataURL());
  await page.locator("video").evaluate((video: HTMLVideoElement) => { video.currentTime = 2.3; });
  await expect.poll(() => skeleton.evaluate((canvas: HTMLCanvasElement) => canvas.toDataURL())).not.toBe(firstPose);
  await expect.poll(() => skeleton.evaluate((canvas: HTMLCanvasElement) => {
    const pixels = canvas.getContext("2d")!.getImageData(0, 0, canvas.width, canvas.height).data;
    return pixels.some((value, index) => index % 4 === 3 && value > 0);
  })).toBe(true);
  await page.screenshot({ path: testInfo.outputPath("video-feedback-overlay.png"), fullPage: true });
  await page.locator("video").evaluate((video: HTMLVideoElement) => { video.currentTime = 0.5; });
  const pausedPose = await skeleton.evaluate((canvas: HTMLCanvasElement) => canvas.toDataURL());
  await page.locator("video").evaluate((video: HTMLVideoElement) => video.play());
  await expect.poll(() => skeleton.evaluate((canvas: HTMLCanvasElement) => canvas.toDataURL())).not.toBe(pausedPose);
  await page.locator("video").evaluate((video: HTMLVideoElement) => video.pause());
  await page.getByRole("checkbox", { name: "Show pose overlay" }).uncheck();
  await expect(skeleton).toHaveCount(0);
  await page.getByRole("checkbox", { name: "Show pose overlay" }).check();
  await expect(skeleton).toBeVisible();

  await page.getByRole("link", { name: "History", exact: true }).click();
  await expect(page.getByRole("listitem")).toHaveCount(1);
  await expect(page.getByRole("checkbox")).toHaveCount(0);
  await expect(page.getByRole("button", { name: /Compare/ })).toHaveCount(0);
  await expect(page.getByText(/Select two/)).toHaveCount(0);
  const feedback = page.getByRole("link", { name: /View feedback/ });
  await expect(feedback).toHaveAttribute("href", new URL(resultUrl).pathname);
  await page.screenshot({ path: testInfo.outputPath("single-video-history.png"), fullPage: true });
  await feedback.click();
  await expect(page).toHaveURL(resultUrl);
  await expect(page.getByRole("heading", { name: "Top fix" })).toBeVisible();
  await expect(page.getByLabel("Cue for your next set")).toBeVisible();
  await expect(page.getByRole("region", { name: "Rep by rep" })).toBeVisible();
  expect(uploads).toBe(1);
});
