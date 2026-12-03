"use client";

import { useEffect, useRef, useState, type RefObject } from "react";

import { drawPose } from "@/lib/pose-overlay";
import type { PoseOverlay } from "@/lib/types";

export function PoseVideo({ src, overlay, videoRef, startTime, endTime, onTimeChange }: {
  src: string; overlay?: PoseOverlay | null; videoRef: RefObject<HTMLVideoElement | null>; startTime?: number;
  endTime?: number; onTimeChange?: (seconds: number) => void;
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  // A trimmed upload plays only the analyzed segment: it stops at the end, replays from the start,
  // and seeking outside the segment snaps back inside it.
  const start = startTime ?? 0;
  const segmented = endTime !== undefined && endTime > start;
  function clamp(video: HTMLVideoElement) {
    if (!segmented) return;
    if (video.currentTime < start) video.currentTime = start;
    else if (video.currentTime > endTime) video.currentTime = endTime;
  }
  const [showOverlay, setShowOverlay] = useState(true);
  const available = Boolean(overlay?.frames.length);

  useEffect(() => {
    const videoElement = videoRef.current, canvasElement = canvasRef.current;
    if (!overlay || !showOverlay || !videoElement || !canvasElement) return;
    const context = canvasElement.getContext("2d");
    if (!context) return;
    const video = videoElement, canvas = canvasElement, ctx = context, data = overlay;
    let videoFrame: number | undefined, animationFrame: number | undefined;
    function paint(time = video.currentTime) {
      if (!video.videoWidth || !video.videoHeight) return;
      const width = canvas.clientWidth || video.videoWidth, height = canvas.clientHeight || video.videoHeight;
      if (canvas.width !== width) canvas.width = width;
      if (canvas.height !== height) canvas.height = height;
      drawPose(ctx, data, video.seeking ? NaN : time, width, height, video.videoWidth, video.videoHeight);
    }
    function cancel() {
      if (videoFrame !== undefined) video.cancelVideoFrameCallback(videoFrame);
      if (animationFrame !== undefined) cancelAnimationFrame(animationFrame);
      videoFrame = animationFrame = undefined;
    }
    function schedule() {
      if (video.paused || video.ended || videoFrame !== undefined || animationFrame !== undefined) return;
      if (typeof video.requestVideoFrameCallback === "function") {
        videoFrame = video.requestVideoFrameCallback((_now, metadata) => {
          videoFrame = undefined;
          paint(metadata.mediaTime);
          schedule();
        });
      } else {
        animationFrame = requestAnimationFrame(() => {
          animationFrame = undefined;
          paint();
          schedule();
        });
      }
    }
    const refresh = () => paint();
    const play = () => { paint(); schedule(); };
    const pause = () => { cancel(); paint(); };
    const observer = typeof ResizeObserver === "undefined" ? undefined : new ResizeObserver(refresh);
    observer?.observe(video);
    const events = ["loadedmetadata", "loadeddata", "seeking", "seeked", "resize"];
    for (const event of events) video.addEventListener(event, refresh);
    video.addEventListener("play", play);
    video.addEventListener("pause", pause);
    paint();
    schedule();
    return () => {
      cancel();
      observer?.disconnect();
      for (const event of events) video.removeEventListener(event, refresh);
      video.removeEventListener("play", play);
      video.removeEventListener("pause", pause);
    };
  }, [overlay, showOverlay, src, videoRef]);

  return (
    <section aria-label="Your video" className="space-y-2.5">
      <div className="evidence-player">
        <video ref={videoRef} src={src} controls playsInline preload="metadata" className="block h-auto w-full object-contain"
          onLoadedMetadata={(event) => { if (startTime !== undefined) event.currentTarget.currentTime = startTime; }}
          onPlay={(event) => {
            const video = event.currentTarget;
            if (segmented && (video.currentTime >= endTime - 0.05 || video.currentTime < start)) video.currentTime = start;
          }}
          onSeeked={(event) => clamp(event.currentTarget)}
          onTimeUpdate={(event) => {
            const video = event.currentTarget;
            if (segmented && video.currentTime >= endTime) {
              video.pause();
              video.currentTime = endTime;
            }
            onTimeChange?.(video.currentTime);
          }} />
        {available && showOverlay && <canvas ref={canvasRef} role="img" aria-label="Pose skeleton overlay"
          className="pointer-events-none absolute inset-0 h-full w-full" />}
      </div>
      {available && <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
        <label className="inline-flex items-center gap-2 py-1 text-sm font-semibold">
          <input type="checkbox" checked={showOverlay} onChange={(event) => setShowOverlay(event.target.checked)} />
          Show pose overlay
        </label>
        <p className="text-xs text-zinc-600">Points mark visible joints; lines connect them as the video plays.</p>
      </div>}
    </section>
  );
}
