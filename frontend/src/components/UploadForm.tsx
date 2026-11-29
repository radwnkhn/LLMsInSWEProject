"use client";

import { useId, useRef, useState, type FormEvent } from "react";

import { FilmingGuide } from "@/components/FilmingGuide";
import { AnalysisProgress } from "@/components/AnalysisProgress";
import { VideoTrimmer, validTrim, type TrimRange } from "@/components/VideoTrimmer";
import { LiftPicker } from "@/components/LiftPicker";
import { ApiError } from "@/lib/api";
import type { Lift } from "@/lib/types";
import { ACCEPT, getVideoDuration, validateVideoFile } from "@/lib/videoFile";

export type UploadArgs = { file: File; lift: Lift; note: string; trim?: TrimRange; onProgress: (percent: number) => void };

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
  const [fileError, setFileError] = useState<string | null>(null);
  const [checking, setChecking] = useState(false);
  const [note, setNote] = useState("");
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [uploadError, setUploadError] = useState<{ message: string; retryable: boolean } | null>(null);
  const fileHintId = useId();
  const noteHintId = useId();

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
      const res = await upload({ file, lift, note, ...(trim ? { trim } : {}), onProgress: setProgress });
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

  return (
    <form onSubmit={onSubmit} className="space-y-6">
      <LiftPicker value={lift} onChange={chooseLift} />
      <button type="button" disabled={!lift} onClick={() => setGuideOpen(true)}
        className="btn btn-secondary btn-sm -mt-2">
        Filming tips
      </button>
      {guideOpen && lift && <FilmingGuide lift={lift} onClose={() => setGuideOpen(false)} />}

      <div>
        <label className="block">
          <span className="eyebrow">Video of your set</span>
          <input type="file" disabled={uploading} accept={ACCEPT} aria-describedby={fileHintId} onChange={(e) => void chooseFile(e.target.files?.[0])}
            className="mt-3 block w-full cursor-pointer rounded-2xl border-2 border-dashed border-black/15 bg-white/70 p-4 text-sm text-zinc-600 transition hover:border-ink/40 hover:bg-white disabled:cursor-not-allowed disabled:opacity-50 file:mr-4 file:cursor-pointer file:rounded-xl file:border-0 file:bg-ink file:px-4 file:py-2.5 file:text-sm file:font-semibold file:text-white" />
        </label>
        <p id={fileHintId} className="mt-2 text-xs text-zinc-500">MP4 or MOV, up to 60 seconds and 200 MB.</p>
      </div>
      {fileError && <p role="alert" className="alert-error">{fileError}</p>}

      {file && <VideoTrimmer key={fileChoice.current} file={file} duration={duration} trim={trim} onChange={setTrim} disabled={uploading} />}

      <div>
        <label className="block">
          <span className="field-label">Anything we should know? (optional)</span>
          <textarea maxLength={NOTE_LIMIT} rows={2} value={note} onChange={(e) => setNote(e.target.value)} aria-describedby={noteHintId}
            placeholder="e.g. last two reps felt slow" className="field mt-1.5 w-full" />
        </label>
        <p id={noteHintId} className="mt-1 text-right text-xs text-zinc-400 tabular-nums">{note.length}/{NOTE_LIMIT}</p>
      </div>

      {uploading && (
        <div className="space-y-2">
          <AnalysisProgress stage="uploading" />
          <div role="progressbar" aria-label="Upload progress" aria-valuemin={0} aria-valuemax={100} aria-valuenow={progress}
            className="h-2.5 overflow-hidden rounded-full bg-black/[0.06]">
            <div className="h-full rounded-full bg-gradient-to-r from-ink to-volt-500 transition-all duration-300" style={{ width: `${progress}%` }} />
          </div>
          <p className="text-right text-sm font-semibold tabular-nums">{progress}%</p>
        </div>
      )}
      {uploadError && (
        <div role="alert" className="alert-error flex items-center justify-between gap-3">
          <span>{uploadError.message}</span>
          {uploadError.retryable && (
            <button type="button" onClick={() => void start()} className="btn btn-danger btn-sm">
              Retry
            </button>
          )}
        </div>
      )}

      <button type="submit" disabled={!lift || !file || checking || uploading || !validTrim(trim, duration)}
        className="btn btn-primary btn-lg w-full">
        Upload
      </button>
    </form>
  );
}
