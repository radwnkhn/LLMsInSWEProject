# Coaching coverage review

The earlier 8/10 result was exact rep-count accuracy from the separate VLM experiment. The production pose pipeline displayed seven counts, all correct. Full coaching requires a displayed count and at least one supported form check. On these ten originals, the unchanged count gate sets the maximum possible full coaching coverage at seven.

## What the measurements support

| Proposed finding | Decision |
| --- | --- |
| Backward torso tilt during an overhead press | Keep the lower-back-arch claim withheld. The current shoulder-to-hip line can estimate tilt in the image, but its backward direction depends on a set-wide hand-position heuristic. No original press clip verifies the direction or whether the peak belongs to the press. A candidate rep needs a visible rack position to establish direction and a stable shoulder-to-hip tilt during the rep. Keep the catalog ID, threshold, and reviewed cue for independent evaluation. |
| Projected hand or shoulder motion | Keep the existing side-view checks and use the same visible-movement wording in the coaching request, result, rep breakdown, and comparisons. Horizontal range alone supports no bar-path diagnosis. A single frame cannot establish the range or its direction. The bench wrist-height finding and annotation describe what the camera shows, including in an oblique recording. |
| Projected joint angles | Label numeric angles as projected in the evidence and measurement tables. Keep the bench shoulder-abduction diagnosis and the conventional deadlift hip extension finding withheld. Camera geometry and occlusion can materially change what a pose estimate represents. [Single-camera exercise measurement study](https://doi.org/10.1016/j.heliyon.2024.e27596) |
| Observed timing | Preserve the late-set notice and describe where findings occurred. Pose measurements establish no cause such as fatigue. Keep the reviewed corrections and cues and the existing validation and fallback behavior. |

The comparison view honors the current evidence limits for saved records, including old spine and lockout metrics. The changes leave the catalog entries and engineering cutoffs in place. They change no exercise selection, segmentation, count, or form-check eligibility.

## Bench lockout

Replayed the four original bench recordings with FFmpeg and MediaPipe. One counted clip supplied a side view (`bench_daksh.mov`), one counted clip was classified front, and the other two had no accepted count. In the side-view clip, inspected the start, turn, end, and three nearby frames after each measured end. The near plate overlaps the arm in the frames needed to verify extension. On the first rep, the projected elbow angle at the selected end was 141°, then 110° and 132° in the following 0.17 seconds, with no reliable visible elbow to adjudicate the change. Another rep showed 178° near its selected end. Neither number establishes extension on its own. The earlier published 141° evidence was near chest height. Moving the sampling window to a later part of the interval did not resolve the phase and visibility problems. [Bench press biomechanics study](https://doi.org/10.3389/fphys.2024.1393235)

If newly recorded bench footage independently establishes full and short finishes, the smallest candidate check uses a stable wrist-height top phase after the turn and before reracking. It would require several consecutive frames with the same clearly visible shoulder, elbow, and wrist. Ambiguous timing, occlusion, or inconsistent projections would continue to withhold the check. The original set provides insufficient evidence to release it.

## Original-video replay

Replayed all ten originals with actual MediaPipe inference and the controlled coaching client. Each clip matched the previous audited status, confirmed fault set, and displayed count. The follow-up on `bench_daksh2.mov` confirmed the updated caption shows the projected wrist-height gap in the recorded frame. That visual check covers one annotation and provides no independent annotation-accuracy estimate.

| Measure | Audited live baseline | Controlled replay |
| --- | ---: | ---: |
| Full coaching | 3/10 | 3/10 |
| Full coaching with a finding and cue | 2/10 | 2/10 |
| Limited result | 4/10 | 4/10 |
| Rejected video | 3/10 | 3/10 |
| Exact displayed rep count across all recordings | 7/10 | 7/10 |
| Correct rep count among displayed counts | 7/7 | 7/7 |

The four limited results include the side-view bench set with an obscured elbow, a front-view conventional deadlift with no applicable catalog check, and two squat sets whose visible movement supports counts only. The other three clips did not pass the existing count reliability checks. Changing coaching wording does not recover evidence for those seven videos.

Run the replay from `backend` with the private originals available.

```powershell
.\.venv\Scripts\python.exe -m tests.coaching_audit --controlled --out tests/fixtures/labeled_videos/private/reports/coaching-coverage-current
```

Regression verification passed 909 backend tests, 251 frontend tests, and 35 browser tests. The backend retained 43 existing skips, and the browser run skipped the deployed-site health check.

## Held-out evidence

The [recording and independent labeling plan](coaching-held-out-plan.md) specifies two new clips per exercise and how to score coaching coverage, precision and recall, rep attribution, annotation accuracy, cue usefulness, and withholding. The new footage and reviewed per-rep form labels are pending. The originals have independent counts but lack the independent form labels needed to score those metrics. Close the coverage expansion on the original data and evaluate the frozen pipeline when the separate recordings are available.
