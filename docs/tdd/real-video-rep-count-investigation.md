# Real Video Rep Count Investigation

All ten recordings went through the upload encoder, real MediaPipe inference, measurement, and the
existing analysis checks. A controlled coaching response kept the run local. The signed-off counts
were held fixed. The measured count is the candidate count produced before the analysis checks.
Coverage is the share of clips that displayed a count. The expected outcome for each clip is still
pending review, so coverage measures what the app displays and does not establish which rejections
were correct.

## Before changes

| Recording | Expected | Measured | Displayed | Finding and originating stage |
| --- | ---: | ---: | ---: | --- |
| `bench_daksh.mov` | 4 | 6 | 6 | Wrist height reversed during a pause between reps and again after the last rep, near 19.55 s and 24.82 s. Neither candidate had the elbow movement of a press. **Segmentation.** |
| `bench_daksh2.mov` | 4 | 4 | 4 | Four distinct wrist cycles were supported by elbow movement. |
| `deadlift_daksh.mov` | 5 | 5 | 5 | Five complete hip-height cycles were visible in the front view. |
| `deadlift_daksh2.mov` | 5 | 4 | 4 | The hips stayed too high relative to the previous floor position for the last lowering phase to reach the height counter's return threshold. Side-view trunk inclination clearly returned on all five lifts. **Counting threshold and signal.** |
| `IMG_7829.MOV` | 5 | 0 | Withheld | The plate and rack obscured the lifter. MediaPipe had usable wrist landmarks on about 2% of frames. The visibility check withheld the result. **Pose estimation, then reliability check.** |
| `IMG_7832.MOV` | 4 | 0 | Withheld | The rack-level view produced inconsistent projected knee angles at standing. The squat segmenter could not establish reliable returns and flagged renewed descents, an abrupt scale change, and lost tracking. **Pose estimation and segmentation.** |
| `IMG_7833.MOV` | 4 | 2 | 2 | Hip height yielded one interval during the set and a second near the end after the last lift. The side-view trunk angle showed four distinct hinge, extension, and return cycles. **Counting signal and segmentation.** |
| `IMG_8242.MOV` | 3 | 0 | Withheld | The feet were outside the frame. MediaPipe had usable ankle landmarks on about 1% of frames, leaving the squat segmenter without a reliable ankle reference. **Pose visibility, then reliability check.** |
| `IMG_8250.MOV` | 3 | 2 | Withheld | The `deadlift` selection expects a floor-to-floor cycle. The unloaded movement starts upright and yielded two closed intervals under that definition. Ankles were usable on about 5% of frames, so the visibility check withheld the count. The exact exercise category remains unconfirmed. **Selection and pose visibility.** |
| `IMG_8251.MOV` | 3 | 0 | Withheld | The chair and framing obscured the arms and legs. MediaPipe produced usable wrist landmarks on about 46% of frames and a bench posture on about 3%. The detector returned squat, and visibility withheld the result. **Pose estimation, with downstream exercise misclassification.** |

Exact count accuracy was **2/10 (20%)** for both measured and displayed counts. Analysis coverage
was **5/10 (50%)**. Two of the five displayed counts were exact.

## Changes supported by the traces

| Failure group | Clips | Smallest supported change |
| --- | --- | --- |
| Side-view deadlift counting signal | `deadlift_daksh2.mov`, `IMG_7833.MOV` | Use tracked torso extension and return to close a rep. Keep hip height as the fallback when the view or torso signal does not support a complete cycle. |
| Bench segmentation | `bench_daksh.mov` | Reject a wrist-height reversal if observed elbow motion contradicts a complete press. |
| Pose tracking and reliability | `IMG_7829.MOV`, `IMG_7832.MOV`, `IMG_8242.MOV`, `IMG_8251.MOV` | Keep withholding. The pose evidence is sparse or geometrically inconsistent through the relevant phases. |
| Unconfirmed exercise selection and pose visibility | `IMG_8250.MOV` | Keep withholding. A confirmed movement category and visible lower-body reference would let the evaluator distinguish a cycle-definition problem from a tracking problem. |

The other five clips were withheld. Their traces do not support relaxing the visibility or squat
return checks. For `IMG_7832.MOV`, high landmark confidence did not make the projected standing
angles reliable. Treating confidence alone as a reason to accept that clip would count setup
movements and still fail to verify the set.

## Test first fixes

- A synthetic bench clip reproduced a false wrist reversal with an elbow that stayed straight.
  The test failed at three reps and passed at two after the fix. The elbow check uses observed
  angles around the wrist reversal and both ends of the candidate. It leaves the wrist result
  in place when a phase lacks enough elbow samples to corroborate or contradict it.
- A synthetic side-view deadlift reproduced a missed return when knee bend changed hip height
  between floor positions. The test failed at two reps and passed at three. A separate test
  verifies that hip-height counting still works when the torso rotation is too small to use.
- Replaying the ten captured pose sequences corrected `bench_daksh.mov`, `deadlift_daksh2.mov`,
  and `IMG_7833.MOV`. Each of the other seven results matched the baseline.

## Fresh evaluation after the fixes

The same `--counts-only` evaluator decoded all ten original files and ran MediaPipe again. The
signed-off labels had the same checksum before and after the changes.

| Metric | Before | After |
| --- | ---: | ---: |
| Exact measured counts across all ten | 2/10 (20%) | 5/10 (50%) |
| Exact displayed counts across all ten | 2/10 (20%) | 5/10 (50%) |
| Analysis coverage | 5/10 (50%) | 5/10 (50%) |
| Exact counts among displayed results | 2/5 (40%) | 5/5 (100%) |

| Recording | Expected | Measured before → after | Displayed before → after |
| --- | ---: | ---: | ---: |
| `bench_daksh.mov` | 4 | 6 → 4 | 6 → 4 |
| `bench_daksh2.mov` | 4 | 4 → 4 | 4 → 4 |
| `deadlift_daksh.mov` | 5 | 5 → 5 | 5 → 5 |
| `deadlift_daksh2.mov` | 5 | 4 → 5 | 4 → 5 |
| `IMG_7829.MOV` | 5 | 0 → 0 | Withheld → withheld |
| `IMG_7832.MOV` | 4 | 0 → 0 | Withheld → withheld |
| `IMG_7833.MOV` | 4 | 2 → 4 | 2 → 4 |
| `IMG_8242.MOV` | 3 | 0 → 0 | Withheld → withheld |
| `IMG_8250.MOV` | 3 | 2 → 2 | Withheld → withheld |
| `IMG_8251.MOV` | 3 | 0 → 0 | Withheld → withheld |

The count evaluation still exits 1 because the five withheld clips did not match their signed-off
counts. Whether those withholds are the expected outcomes remains pending human review.

The full backend suite went from 851 passing tests to 854, with the same 43 skips. All 250 frontend
unit tests and 35 local browser tests passed. The browser suite skipped its configured hosted
deployment check. The original and rerun evaluator reports are saved locally in `private/reports/counts/`
and `private/reports/counts-after/` under `backend/tests/fixtures/labeled_videos/`.
