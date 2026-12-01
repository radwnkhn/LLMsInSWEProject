"use client";

import { useId, useRef, useState, type DragEvent, type FormEvent } from "react";

import { FilmingGuide } from "@/components/FilmingGuide";
import { AnalysisProgress } from "@/components/AnalysisProgress";
import { VideoTrimmer, validTrim, type TrimRange } from "@/components/VideoTrimmer";
import { LiftPicker } from "@/components/LiftPicker";
import { ApiError } from "@/lib/api";
import { FILMING_GUIDES } from "@/lib/filming";
import type { Lift } from "@/lib/types";
import { ACCEPT, getVideoDuration, validateVideoFile } from "@/lib/videoFile";

export type UploadArgs = {
  file: File; lift: Lift; note: string; trim?: TrimRange; blurFaces: boolean; onProgress: (percent: number) => void;
};

type Props = {
  upload: (args: UploadArgs) => Promise<{ analysis_id: string }>;
  readDuration?: (file: File) => Promise<number>;
  onUploaded?: (analysisId: string) => void;
  initialLift?: Lift | null;
  initialGuideOpen?: boolean;
};

const NOTE_LIMIT = 300;

function isRetryable(err: unknown) {
  return !(err instanceof ApiError) || err.status === 0 || err.status >= 500;
}

/** A 5xx is our fault, so don't ask the lifter to check their connection. */
function retryMessage(err: unknown) {
  return err instanceof ApiError && err.status >= 500
    ? "Upload failed. Something went wrong on our end. Please try again in a moment."
    : "Upload failed. Check your connection and try again.";
}

export function UploadForm({ upload, readDuration = getVideoDuration, onUploaded, initialLift = null, initialGuideOpen = false }: Props) {
  const [lift, setLift] = useState<Lift | null>(initialLift);
  const [guideOpen, setGuideOpen] = useState(Boolean(initialLift && initialGuideOpen));
  const [guideSeen, setGuideSeen] = useState(Boolean(initialLift && initialGuideOpen));
  const [file, setFile] = useState<File | null>(null);
  const [duration, setDuration] = useState<number | null>(null);
  const [trim, setTrim] = useState<TrimRange | null>(null);
  const fileChoice = useRef(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const dragDepth = useRef(0);
  const [dragging, setDragging] = useState(false);
  const [fileError, setFileError] = useState<string | null>(null);
  const [checking, setChecking] = useState(false);
  const [note, setNote] = useState("");
  const [blurFaces, setBlurFaces] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [uploadError, setUploadError] = useState<{ message: string; retryable: boolean } | null>(null);
  const fileHintId = useId();
  const fileLabelId = useId();
  const fileStatusId = useId();
  const noteHintId = useId();
  const blurHintId = useId();

  function chooseLift(next: Lift) {
    setLift(next);
    if (!guideSeen) {
      setGuideOpen(true);
      setGuideSeen(true);
    }
  }

  async function chooseFile(picked: File | undefined) {
    const choice = ++fileChoice.current;
    setFile(null);
    setDuration(null);
    setTrim(null);
    setChecking(false);
    setFileError(null);
    setUploadError(null);
    if (!picked) return;
    const typeError = validateVideoFile(picked, null);
    if (typeError) {
      setFileError(typeError);
      return;
    }
    setChecking(true);
    let duration: number | null = null;
    try {
      duration = await readDuration(picked);
    } catch {
      duration = null; // the server checks the length too
    }
    if (choice !== fileChoice.current) return;
    setChecking(false);
    setDuration(duration !== null && Number.isFinite(duration) ? duration : null);
    const error = validateVideoFile(picked, duration);
    if (error) setFileError(error);
    else setFile(picked);
  }

  async function start() {
    if (!file || !lift || !validTrim(trim, duration)) return;
    setUploading(true);
    setUploadError(null);
    setProgress(0);
    try {
      const res = await upload({ file, lift, note, blurFaces, ...(trim ? { trim } : {}), onProgress: setProgress });
      onUploaded?.(res.analysis_id);
    } catch (err) {
      const retryable = isRetryable(err);
      setUploadError({
        message: retryable ? retryMessage(err) : (err as ApiError).detail,
        retryable,
      });
    } finally {
      setUploading(false);
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    void start();
  }

  function onDragEnter(event: DragEvent) {
    if (uploading || !event.dataTransfer.types.includes("Files")) return;
    dragDepth.current++;
    setDragging(true);
  }

  function onDragLeave() {
    dragDepth.current = Math.max(0, dragDepth.current - 1);
    if (dragDepth.current === 0) setDragging(false);
  }

  function onDrop(event: DragEvent) {
    event.preventDefault();
    dragDepth.current = 0;
    setDragging(false);
    if (uploading || !event.dataTransfer.files.length) return;
    if (inputRef.current) inputRef.current.value = "";
    void chooseFile(event.dataTransfer.files[0]);
  }

  const guide = lift ? FILMING_GUIDES[lift] : null;

  return (
    <form onSubmit={onSubmit} className="upload-workbench">
      <div className="upload-lifts">
        <LiftPicker value={lift} onChange={chooseLift} />
        <div className="filming-strip">
          <div>
            <p className="font-semibold">Camera setup</p>
            <p className="text-sm">{guide?.caption ?? "Choose a lift for framing and camera tips."}</p>
          </div>
          <button type="button" disabled={!lift} onClick={() => setGuideOpen(true)} className="btn btn-secondary btn-sm">
            Filming tips
          </button>
        </div>
      </div>
      {guideOpen && lift && <FilmingGuide lift={lift} onClose={() => setGuideOpen(false)} />}

      <div className="upload-media">
        <div>
          <p id={fileLabelId} className="training-label">Video of your set</p>
          <label className="video-dropzone" data-dragging={dragging} data-ready={Boolean(file)}
            onDragEnter={onDragEnter} onDragLeave={onDragLeave}
            onDragOver={(event) => {
              event.preventDefault();
              event.dataTransfer.dropEffect = uploading ? "none" : "copy";
            }} onDrop={onDrop}>
            <input ref={inputRef} type="file" disabled={uploading} accept={ACCEPT} className="sr-only"
              aria-labelledby={fileLabelId} aria-describedby={`${fileHintId} ${fileStatusId}`}
              onChange={(event) => {
                void chooseFile(event.target.files?.[0]);
                event.target.value = "";
              }} />
            <span className="dropzone-arrow" aria-hidden="true">{file ? "✓" : "↑"}</span>
            <strong id={fileStatusId} aria-live="polite">{dragging ? "Drop to attach video" : file ? file.name : "Choose a video"}</strong>
            <span className="text-sm">{file ? "Choose a different video" : "or drag and drop it here"}</span>
          </label>
          <p id={fileHintId} className="mt-2 text-xs text-zinc-600">MP4 or MOV, up to 60 seconds and 200 MB.</p>
        </div>
        {checking && <p role="status" className="muted">Checking your video…</p>}
        {fileError && <p role="alert" className="alert-error">{fileError}</p>}

        {file && <VideoTrimmer key={fileChoice.current} file={file} duration={duration} trim={trim} onChange={setTrim} disabled={uploading} />}

        <div>
          <label className="flex items-center gap-2 text-sm font-semibold">
            <input type="checkbox" checked={blurFaces} disabled={uploading} aria-describedby={blurHintId}
              onChange={(event) => setBlurFaces(event.target.checked)} />
            Blur faces
          </label>
          <p id={blurHintId} className="mt-1 text-xs text-zinc-600">
            When enabled, we blur detected faces before saving the video or sending frames for AI coaching.
            Automatic blurring may miss faces.
          </p>
        </div>

        <div>
          <label className="block">
            <span className="field-label">Anything we should know? (optional)</span>
            <textarea maxLength={NOTE_LIMIT} rows={2} value={note} onChange={(e) => setNote(e.target.value)} aria-describedby={noteHintId}
              placeholder="e.g. last two reps felt slow" className="field mt-1.5 w-full" />
          </label>
          <p id={noteHintId} className="mt-1 text-right text-xs text-zinc-500 tabular-nums">{note.length}/{NOTE_LIMIT}</p>
        </div>

        {uploading && (
          <div className="space-y-2">
            <AnalysisProgress stage={progress >= 100 ? "preparing" : "uploading"} />
            <div role="progressbar" aria-label="Upload progress" aria-valuemin={0} aria-valuemax={100} aria-valuenow={progress}
              className="h-2.5 overflow-hidden rounded-full bg-black/[0.06]">
              <div className="h-full rounded-full bg-volt-500 transition-[width] duration-300" style={{ width: `${progress}%` }} />
            </div>
            <p className="text-right text-sm font-semibold tabular-nums">{progress}%</p>
          </div>
        )}
        {uploadError && (
          <div role="alert" className="alert-error flex items-center justify-between gap-3">
            <span>{uploadError.message}</span>
            {uploadError.retryable && (
              <button type="button" onClick={() => void start()} className="btn btn-danger btn-sm">Retry</button>
            )}
          </div>
        )}

        <button type="submit" disabled={!lift || !file || checking || uploading || !validTrim(trim, duration)}
          className="btn btn-primary btn-lg w-full">
          Upload <span aria-hidden="true">↗</span>
        </button>
      </div>
    </form>
  );
}
