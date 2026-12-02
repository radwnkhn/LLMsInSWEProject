"use client";

import { useEffect, useRef, useState } from "react";

export type TrimRange = { start: number; end: number };
export function validTrim(trim: TrimRange | null, duration: number | null) {
  return trim === null || (duration !== null && Number.isFinite(trim.start) && Number.isFinite(trim.end)
    && trim.start >= 0 && trim.end > trim.start && trim.end <= duration);
}

export function VideoTrimmer({ file, duration, trim, onChange, disabled }: {
  file: File; duration: number | null; trim: TrimRange | null;
  onChange: (range: TrimRange | null) => void; disabled: boolean;
}) {
  const video = useRef<HTMLVideoElement>(null);
  const previewing = useRef(false);
  const [source, setSource] = useState<string | undefined>();
  const [previewError, setPreviewError] = useState(false);
  useEffect(() => {
    if (typeof URL.createObjectURL !== "function") return;
    const objectURL = URL;
    const url = objectURL.createObjectURL(file);
    setSource(url);
    return () => objectURL.revokeObjectURL(url);
  }, [file]);
  const valid = validTrim(trim, duration);
  const wholeDuration = Math.floor(duration ?? 0);

  function change(range: TrimRange | null) {
    video.current?.pause();
    previewing.current = false;
    onChange(range);
  }

  async function preview() {
    if (!video.current || !trim || !valid) return;
    video.current.currentTime = trim.start;
    previewing.current = true;
    try {
      await video.current.play();
    } catch {
      previewing.current = false;
      setPreviewError(true);
    }
  }

  return (
    <section aria-label="Choose the part of your video to analyze" className="card space-y-4 p-5">
      <h2 className="section-title">Preview your set</h2>
      <video ref={video} src={source} controls playsInline preload="metadata" aria-label="Video preview"
        className="media max-h-72"
        onTimeUpdate={() => {
          if (previewing.current && trim && video.current && video.current.currentTime >= trim.end) {
            video.current.pause();
            previewing.current = false;
          }
        }} onError={() => setPreviewError(true)} />
      <p className="muted">Optionally exclude setup, walking, or movements after your set. Your full video stays available.</p>
      {previewError && <p className="alert-warn">This browser couldn’t preview the video. You can still upload the full video.</p>}
      {duration !== null && wholeDuration >= 1 && Number.isFinite(duration) ? (
        <>
          <p className="text-sm font-semibold tabular-nums" aria-live="polite">{trim
            ? `Selected: ${(trim.end - trim.start).toFixed(0)} seconds (${trim.start.toFixed(0)}–${trim.end.toFixed(0)}s)`
            : `Full video: ${duration.toFixed(1)} seconds`}</p>
          {!trim ? <button type="button" disabled={disabled} onClick={() => change({ start: 0, end: wholeDuration })}
            className="btn btn-secondary">Choose a segment</button> : (
            <fieldset disabled={disabled} className="space-y-4">
              <legend className="eyebrow mb-1">Analysis segment</legend>
              <div className="relative h-2.5 overflow-hidden rounded-full bg-black/[0.06]" aria-hidden="true">
                <div className="absolute h-full rounded-full bg-volt-400" style={{ left: `${100 * trim.start / duration}%`, width: `${Math.max(0, 100 * (trim.end - trim.start) / duration)}%` }} />
              </div>
              <label className="block text-sm">Segment start
                <input type="range" min={0} max={wholeDuration} step={1} value={Number.isFinite(trim.start) ? trim.start : 0}
                  onChange={(e) => change({ ...trim, start: Number(e.target.value) })} className="mt-1 block w-full" />
              </label>
              <label className="block text-sm">Start time (seconds)
                <input type="number" min={0} max={wholeDuration} step={1} value={Number.isFinite(trim.start) ? trim.start : ""}
                  onChange={(e) => change({ ...trim, start: Math.floor(e.target.valueAsNumber) })} className="field ml-2 w-24 py-1" />
              </label>
              <label className="block text-sm">Segment end
                <input type="range" min={0} max={wholeDuration} step={1} value={Number.isFinite(trim.end) ? trim.end : wholeDuration}
                  onChange={(e) => change({ ...trim, end: Number(e.target.value) })} className="mt-1 block w-full" />
              </label>
              <label className="block text-sm">End time (seconds)
                <input type="number" min={0} max={wholeDuration} step={1} value={Number.isFinite(trim.end) ? trim.end : ""}
                  onChange={(e) => change({ ...trim, end: Math.floor(e.target.valueAsNumber) })} className="field ml-2 w-24 py-1" />
              </label>
              {!valid && <p role="alert" className="alert-error">Choose a start and end within the video, with the end after the start.</p>}
              <div className="flex flex-wrap items-center gap-3">
                <button type="button" disabled={!valid} onClick={() => void preview()} className="btn btn-primary">Preview selection</button>
                <button type="button" onClick={() => change(null)} className="btn btn-secondary">Reset to full video</button>
              </div>
            </fieldset>
          )}
        </>
      ) : <p className="muted">The duration couldn’t be read here. The full video will be checked after upload.</p>}
    </section>
  );
}
