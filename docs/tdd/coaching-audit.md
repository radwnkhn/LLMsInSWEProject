# Live coaching audit

The rep-counting work is recorded in `25ca13d`. Production pose results remained at 7/10 exact with 7/7 correct displayed counts. The separate native-JSON hybrid replay reached 8/10 with 8/8 correct returned counts. This work evaluates coaching without reopening either counting path.

## Before

Claude Sonnet 5.5 processed the five coaching-eligible original clips through the existing production analysis and correction loop. Two count-only clips and three rejected clips made no API calls. Four of five coaching requests validated on the first attempt and one retried. All five eventually returned coaching. The six API calls took 28.99 seconds and cost an estimated $0.13619. The five released explanations ranged from 104 to 198 words. [Anthropic pricing](https://platform.claude.com/docs/en/about-claude/pricing)

| Clip | Baseline finding |
| --- | --- |
| `bench_daksh.mov` | Top correction interpreted horizontal wrist range as an inconsistent bar path. The annotation records a single frame, which does not establish consistency of a path. Projected lockout findings remain for independent review. |
| `bench_daksh2.mov` | Top correction interpreted the front projection as shoulder abduction up to 179° and prescribed 45°. The app did not measure anatomical abduction or establish an individualized target. Wrist-height differences remain for independent review. |
| `deadlift_daksh.mov` | All four catalog checks required a side view. A retry blocked an uncited claim, but the release reply still described front-view hip and knee angle ranges as form evidence. |
| `deadlift_daksh2.mov` | The head/shoulder/hip angle was reported as back rounding. The coaching also linked projected wrist travel to a loose upper back, a cause the video does not establish. |
| `IMG_7833.MOV` | Top correction and annotation interpreted a head-and-torso angle as back rounding. Its separate lockout observations remain for independent review. |

The production coaching prompt, schema, validator, three-attempt correction loop, annotated-frame selector, results, and trainer grading were inspected. The existing trainer workflow records a primary fault and agreement with Alibi after an independent answer. It does not record every observable fault by repetition, so it cannot establish fault precision or recall by itself.

The [evidence review](coaching-evidence.md) covers all 19 catalog fault entries and documents the boundaries of the projection and coaching sources. The [independent review checklist](coaching-review-checklist.md) identifies the clips and measurements requiring a trainer’s review. A human counting sign-off cannot substitute for form labels.

## Changes

- Suppressed coaching diagnoses based on the deadlift and Romanian deadlift spine proxies, bench elbow-flare, bar-travel and lockout proxies, conventional deadlift hip lockout when the estimate cannot establish extension, and the overhead lower-back-arch proxy. Catalog IDs and thresholds remain available for technical and trainer review. The retained horizontal path fields describe the visible pose estimate and do not assert bar direction or spinal position.
- Required a clear, in-rep evidence frame for a fault citation. The intermediate bench reruns initially selected a frame near the chest, then still did so when the candidate was restricted to the later part of the detected rep. The final rule withholds bench lockout until the phase can be observed reliably. Horizontal range still has a rep-level measurement, with no single-frame annotation purporting to demonstrate the trajectory.
- Kept the existing reply schema, correction attempts, and fallback. The model chooses the most relevant supported fault and rep citations. For released feedback it selects reviewed wording and a short cue associated with that fault. The application presents observed movement, reps, measured evidence, a practical change, a cue, and visibility limits separately. Notes about pain still trigger the existing referral.
- Added regressions for unsupported projections, an otherwise valid rep number attached to the wrong finding, nonfinite supporting values, unrelated cues, contradictory observations, missing or wrong-phase evidence, and unsafe rendering of missing landmarks. The existing malformed-output and correction/fallback tests continue to exercise the same pipeline.

I also reviewed the saved images. The baseline spine captions occurred at upright deadlift positions. The projected bench shoulder-abduction caption did not match an observable anatomical angle. In a follow-up, the `IMG_7833.MOV` hip annotation placed the hip estimate on the plate even though the lifter was upright. The workflow now withholds that hip-lockout claim. An estimate above the confidence cutoff can still land on an occluding object.

## After

The final comparison combines the complete ten-clip rerun with a rerun of the three conventional deadlift recordings after the final hip-lockout change. It uses the latest result for each clip and confirms the same displayed count or rejection on all ten. The hybrid VLM counting experiment was outside the coaching run. [Anthropic pricing](https://platform.claude.com/docs/en/about-claude/pricing)

| Metric | Before | Final |
| --- | ---: | ---: |
| Exact displayed counts across the dataset | 7/10 | 7/10 |
| Accuracy among displayed counts | 7/7 | 7/7 |
| Full / limited / rejected | 5 / 2 / 3 | 3 / 4 / 3 |
| First-attempt validation among coached clips | 4/5 | 3/3 |
| Clips requiring correction | 1/5 | 0/3 |
| API calls in the comparison | 6 | 3 |
| Median API latency per attempt | 4.81 s | 2.32 s |
| Total API latency | 28.99 s | 6.55 s |
| Estimated API cost | $0.13619 | $0.05577 |
| Words in released explanation | 104–198 | 9–12 |

The four unsupported top claims identified in the baseline no longer appear. Two videos moved from full coaching to limited because none of their catalog checks could be assessed. Among the three videos that received full results in both runs, all three validated on the first attempt in both runs. The overall API reduction includes withholding requests on recordings that offered no supported form checks. The recorded estimated API spend across the baseline, final comparisons, and intermediate checks totaled $0.36139.

| Clip | Final finding and evidence review |
| --- | --- |
| `bench_daksh.mov` | Count 4, limited. Withheld bar-path and lockout claims. The phase trial could not reliably locate lockout. |
| `bench_daksh2.mov` | Count 4, full. Reports projected wrist-height differences on reps 1–4. The annotation on rep 3 shows different wrist heights in the image. The oblique view limits interpretation as a true press asymmetry, and the correction is conditional on a barbell press. |
| `deadlift_daksh.mov` | Count 5, limited. The front view supplied none of the catalog’s side-view evidence. |
| `deadlift_daksh2.mov` | Count 5, full. Reports projected horizontal hand motion on reps 1–2. A single-frame annotation would not establish a trajectory, and the output makes no spine diagnosis or claim about the cause of the movement. |
| `IMG_7833.MOV` | Count 4, full. No supported faults identified from the checks available. The occluded hip-lockout annotation was withheld. |
| `IMG_7832.MOV` and `IMG_8242.MOV` | Counts 4 and 3 respectively. Both remain limited to their counts. |
| `IMG_7829.MOV`, `IMG_8250.MOV`, `IMG_8251.MOV` | All three remain rejected by the pose pipeline. |

Fault precision, recall, real-world missed faults, trainer ratings of cue usefulness, and independently confirmed annotation accuracy remain unscored. The image review verifies how the shown frames support or limit specific claims. Stable per-rep ground truth and unseen clips are needed to measure generalization. The [independent review checklist](coaching-review-checklist.md) identifies which claims to check next.

## Verification

The final backend suite passed 895 tests with 43 existing skips. The frontend suite passed 251 tests, and the browser suite passed 35 with its existing deployed-health check skipped. The new tests reproduced their target failures before implementation. Existing selection, counting, grading, and moderation tests still check their original behavior. Fixtures that assumed full bench coaching now explicitly test either an eligible recording or a measurements-only outcome.

## Rerunning the audit

From `backend` with the configured provider and private consented fixtures available.

```powershell
.\.venv\Scripts\python.exe -m tests.coaching_audit --out tests/fixtures/labeled_videos/private/reports/coaching-current
```

This audit records released feedback, replies and failures by attempt, and local annotations. The comparison above uses `coaching-before`, `coaching-reviewed`, and the `coaching-hip-check` follow-up in that private report directory. Pass repeated `--video` options for a targeted follow-up. Scored fault precision and recall still require the separate independently reviewed manifest checked by `tests.real_video_regression`.

See the [coverage review](coaching-coverage-review.md) for the later MediaPipe replay and the [held-out evaluation plan](coaching-held-out-plan.md) for prospective per-rep scoring.
