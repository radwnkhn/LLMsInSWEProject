"use client";

import { formatTime } from "@/lib/format";
import type { AnnotatedFrameData } from "@/lib/types";

export function AnnotatedFrame({ frame, onPlayFrom }: { frame: AnnotatedFrameData; onPlayFrom: (seconds: number) => void }) {
  const time = formatTime(frame.timestamp);
  return (
    <figure className="annotation-evidence">
      <button type="button" aria-label={`Play rep ${frame.rep} from the start`} data-rep-start={frame.rep_start_time}
        onClick={() => onPlayFrom(frame.rep_start_time)}>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={frame.image_url} alt={`Rep ${frame.rep} at ${time} with the measurement ${frame.label}`} />
      </button>
      <figcaption className="min-w-0 space-y-1 text-sm text-forest">
        <strong className="block">Annotated frame</strong>
        <span>{`Rep ${frame.rep} · ${time} · ${frame.label}`}</span>
      </figcaption>
    </figure>
  );
}
