# Blind VLM rep-count experiment

The experiment compares the same ten signed-off counts with the existing pose pipeline and Alibi’s configured Claude Sonnet 5.5. The VLM receives JPEGs sampled at four frames per second across each recording, with the original timestamps on the images. Exercise labels, the selected exercise, expected counts, and pose predictions are used only for scoring after the model replies. Original videos, structured replies, and results stay in the ignored private fixture directory.

The experiment checks agreement between count and intervals, requires three distinct chronological sample times per complete rep, and rejects contradictory or ambiguous movement claims. The replay uses the pose count whenever it is available. For a withheld pose result it considers a validated VLM reply only if the detected lift agrees with the user’s selection. These checks can reject inconsistent claims. Visual accuracy is measured separately against the signed-off counts.

Run the evaluation from `backend` with access to the configured provider.

```powershell
.\.venv\Scripts\python.exe -m tests.real_video_regression --counts-only --out tests/fixtures/labeled_videos/private/reports/counts-vlm-baseline
.\.venv\Scripts\python.exe -m tests.vlm_rep_experiment --pose-report tests/fixtures/labeled_videos/private/reports/counts-vlm-baseline/report.json
```

The VLM script writes `report.json` to `backend/tests/fixtures/labeled_videos/private/reports/vlm-rep-experiment/`. It records accepted and withheld counts, structured evidence, sampling and API durations, token usage, and estimated API cost using Alibi’s model price table. [Anthropic model pricing](https://platform.claude.com/docs/en/about-claude/pricing).

## Cropped deadlift diagnostic

The reviewer confirmed conventional deadlift for `IMG_8250.MOV`. The manifest records that exercise and retains the signed-off count of three. MediaPipe found usable shoulders and hips in 304 of 367 frames and ankles in 18. The conventional deadlift counter found two floor-to-floor candidates. The existing Romanian deadlift counter found three standing-to-standing hinge candidates at approximately 2.1–5.0, 5.1–7.3, and 7.5–10.3 seconds. Both paths returned `BODY_NOT_VISIBLE` and made zero coaching calls. The visible upper body supports the hinge cycles, while the crop hides the floor phase needed to substantiate the confirmed conventional selection.

## Test coverage

The controlled tests exercise full-timeline sampling, a blind request, count and interval consistency, missing phase evidence, ambiguous or overlapping movements, exercise mismatch, malformed output, and API failure. A request test reproduced the missing experiment token budget and verifies that the existing 2,048-token coaching default still applies. The longer response budget is used only by the experiment.

The full backend suite passed 875 tests with 43 existing skips. After the request-budget change, 100 focused tests passed, including all 18 experiment checks. The frontend rerun passed all 250 tests with a longer local timeout. The browser rerun used a prebuilt frontend and passed 35 tests with one existing deployment check skipped.

The dataset contains the ten original clips. No independently labeled held-out recordings were available for this run.

## Results and release decision

The ten-clip replay recovered zero additional validated counts and left all seven correct pose results intact. Alibi continues to use the existing pose path. Five clips receive full results with the controlled coaching client, two receive limited pose counts, and three remain unable to analyze. Claude was used live for counting only.

| Method | Exact counts across all ten | Accuracy among counts returned | Count coverage | Incorrect counts |
| --- | ---: | ---: | ---: | ---: |
| MediaPipe and deterministic analysis | 7/10 (70%) | 7/7 (100%) | 7/10 (70%) | 0 |
| Claude only, after response validation | 5/10 (50%) | 5/5 (100%) | 5/10 (50%) | 0 |
| Pose-first hybrid replay | 7/10 (70%) | 7/7 (100%) | 7/10 (70%) | 0 |

The VLM-only accuracy in the table scores numerical counts. Four of the five accepted counts also matched the reviewed exercise. The replay enforces the selected exercise and rejects the other count.

| Recording | Reviewed reps | Previous and fresh pose result | Blind Claude result | Hybrid replay |
| --- | ---: | --- | --- | --- |
| `bench_daksh.mov` | 4 | 4, full | Withheld. Proposed 4 with unsupported timestamps. | 4, full |
| `bench_daksh2.mov` | 4 | 4, full | Withheld. Proposed 4 and reported ambiguous movement. | 4, full |
| `deadlift_daksh.mov` | 5 | 5, full | Withheld. Proposed 5 with unsupported timestamps. | 5, full |
| `deadlift_daksh2.mov` | 5 | 5, full | 5, conventional deadlift | 5, full |
| `IMG_7829.MOV` | 5 | Withheld | Withheld. Described 5 equipment cycles in a malformed reply. | Withheld |
| `IMG_7832.MOV` | 4 | 4, limited pose | 4, squat | 4, limited pose |
| `IMG_7833.MOV` | 4 | 4, full | 4, conventional deadlift | 4, full |
| `IMG_8242.MOV` | 3 | 3, limited pose | 3, squat | 3, limited pose |
| `IMG_8250.MOV` | 3 | Withheld | 3, classified as Romanian deadlift | Withheld. Exercise mismatch. |
| `IMG_8251.MOV` | 3 | Withheld | Withheld. The model described several motions behind the chair and abstained. | Withheld |

For `IMG_7829.MOV`, visual review supports the equipment signal. The same plate drops and rises through five cycles, with the low points at about 10.5, 13.5, 16.5, 19.3, and 22.0 seconds. The pressing joints remain occluded. Claude’s reply contained prose and markup outside its JSON object and failed validation. The result identifies visible equipment as a promising signal, with one recording and one usable visual example to judge it by. For `IMG_8251.MOV`, the chair and framing conceal the pressing motion, and Claude declined to count it. An unobstructed angle showing the arm and torso would make those two recordings easier to assess.

The live experiment sent 916 frames in ten requests. The requests used an estimated **$0.814** with a median of **20.1 seconds** at the API and **9 minutes 44 seconds** elapsed for the serial run including local compression and sampling. The three requests that a pose-first workflow would have needed cost **$0.206** combined and took a median of **13.4 seconds** at the API. The initial truncated pilot cost an estimated **$0.103** separately. [Anthropic pricing](https://platform.claude.com/docs/en/about-claude/pricing).

## Final native JSON experiment

The Claude Messages API supports a native JSON response schema via `output_config.format`. The experiment requests that format through the existing client. The provider enforces structure and field types for completed structured replies. The local schema still enforces evidence lengths and numeric bounds, and the existing rules still check timestamps, complete phase evidence, exclusions, overlap, counts, and selected exercise. Coaching requests continue to use their existing format. [Anthropic structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs).

The three pose-withheld clips each receive two independent, blind requests using the original four-frame-per-second sampling. Repeated support requires a validated count for the selected lift in both replies and agreement on the count. Interval evidence is then reviewed against the recording. The replay carries forward the seven pose counts from the comparison report. It sends no expected counts, signed-off intervals, or pose predictions with the frames.

Run from `backend`. The private report includes both responses for each targeted clip and the timestamps supplied with the images.

```powershell
.\.venv\Scripts\python.exe -m tests.vlm_rep_experiment --structured-withheld --pose-report tests/fixtures/labeled_videos/private/reports/counts-vlm-baseline/report.json
```

All six replies parsed. Both replies for `IMG_7829.MOV` returned five validated bench-press reps. Visual review of the exact returned start, turn, and end frames in each trial confirmed that the same plate started high, lowered, and returned high on all five intervals. The shared turn timestamps were approximately 10.5, 13.8, 16.5, and 22.3 seconds. The fourth turn was at 19.27 and 19.50 seconds in the two replies. The previous malformed reply also included an excluded-movement timestamp of 25.8 seconds that was absent from the input. Parsing the old JSON object for diagnosis still produced `invalid_timestamps`.

| Recording | First native reply | Second native reply | Hybrid replay | Estimated cost | Combined API time |
| --- | --- | --- | --- | ---: | ---: |
| `IMG_7829.MOV` | 5 bench reps | 5 bench reps | 5, count only | $0.215 | 36.5 s |
| `IMG_8250.MOV` | 3 Romanian deadlift reps | Abstained | Withheld, conventional deadlift selection | $0.099 | 20.7 s |
| `IMG_8251.MOV` | Abstained | Abstained | Withheld, pressing motion obscured | $0.100 | 7.9 s |

The hybrid replay reached **8/10 exact counts and 80% coverage**, up from 7/10 and 70% on the existing pose path. All eight returned counts matched the labels. The six live requests added an estimated **$0.414**, with a median API time of **10.4 seconds** per request and **91.7 seconds** overall including frame preparation. Pricing uses the model’s published input and output rates. [Anthropic pricing](https://platform.claude.com/docs/en/about-claude/pricing).

The result supports count-only use of equipment motion for this recording. Both successful trials came from the same camera setup and set, and the other two withheld clips supplied no additional positive examples. With no independently reviewed held-out clips, the production path remains pose-based. The experimental reply schema contains count evidence and excludes coaching and biomechanical measurements.

All 23 focused experiment checks passed, including five new checks for native transport, local validation, and repeated agreement. The full backend suite passed 881 tests with 43 existing skips. The fresh MediaPipe report matched the previous report on all ten cases, including the seven correct counts and the three withheld counts.
