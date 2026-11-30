import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import userEvent from "@testing-library/user-event";

import { UploadForm } from "@/components/UploadForm";
import { isLift, liftLabel } from "@/lib/lifts";
import type { Lift } from "@/lib/types";

const EXERCISES = [
  ["bicep_curl", "Bicep Curl", /side view/i, /hips and camera-facing arm in frame/i, true],
  ["push_up", "Push-up", /side view/i, /whole body/i, false],
  ["lateral_raise", "Lateral Raise", /front view/i, /hips and both arms in frame/i, true],
] as const;

describe("Exercise expansion", () => {
  it.each(EXERCISES)("opens the filming guide after picking %s", async (id, name, view, framing, limited) => {
    render(<UploadForm upload={vi.fn()} readDuration={async () => 10} />);
    expect(isLift(id)).toBe(true);
    expect(liftLabel(id as Lift)).toBe(name);
    const option = screen.getByRole("radio", { name });
    const thumbnail = option.closest("label")?.querySelector("img");
    expect(thumbnail).toHaveAttribute("src", `/framing/${id}.svg`);
    expect(thumbnail).toHaveAttribute("alt", "");
    await userEvent.click(option);
    expect(option).toBeChecked();
    const guide = screen.getByRole("dialog", { name: `Filming tips: ${name}` });
    expect(within(guide).getByRole("img", { name: `Example of correct framing for a ${name.toLowerCase()}` }))
      .toHaveAttribute("src", `/framing/${id}.svg`);
    expect(guide).toHaveTextContent(view);
    expect(guide).toHaveTextContent(framing);
    const validation = /rep counting and form feedback are still being validated/i;
    if (limited) {
      expect(guide).toHaveTextContent(validation);
    } else {
      expect(guide).not.toHaveTextContent(validation);
    }
  });
});
