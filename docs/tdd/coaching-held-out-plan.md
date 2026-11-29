# Held-out coaching evaluation

Record ten new videos after choosing the code revision to evaluate. Use two new, independently recorded sets per exercise. Aim for three to five complete reps per set, with a brief visible setup and finish. Use manageable loads and ask a trainer to choose safe variations. Keep the camera fixed and level, fit the athlete and load in the frame, and keep the joints needed for the planned check visible. For a bench press side view, position the camera so the near plate leaves the working shoulder, elbow, and wrist visible. Rotate athletes across exercises where practical. Capture consent for private review and for any planned live-provider evaluation.

| Exercise | Controlled recording | Recording with an observable variation |
| --- | --- | --- |
| Squat | Side view with a steady torso and repeatable depth. | Side view with one or two deliberately shallower reps where full range was intended. Keep the hip and knee visible at the bottom. |
| Conventional deadlift | Side view with a steady initial pull and a visible hip at the top. | Side view showing one or two reps where the torso tips forward early. If the plate blocks the hip at the top, label hip extension unassessable on those reps. |
| Bench press | Side view of a light, full-range press with the elbow visible at the return to the top. | Side view of a light set with one or two clearly shortened finishes, supervised and labeled against the stated full-range intent. If another rep briefly occludes the elbow, label that rep unassessable for lockout. |
| Overhead press | Side view of a controlled press with visible shoulders, hips, and the rack position. | Side view of a naturally occurring backward torso tilt, using a manageable load. Mark when and how long the torso tilts. Label lumbar position separately if it can be assessed. |
| Romanian deadlift | Side view of a controlled hinge with a steady, comfortable knee bend. | Side view showing a visible increase in knee bend on one or two reps while retaining the hinge. |

For each recording, use the trainer's observations to determine what to label. A planned variation can be absent, intentional for the exercise goal, or unassessable in the footage. Keep those outcomes. If the new recordings contain no genuinely obscured check, report the withholding metric as unavailable and say why.

## Independent labels

1. Freeze the code revision, pose model, catalog, and coaching-provider configuration before any held-out run. Keep new files and labels separate from the original ten. Save originals in `backend/tests/fixtures/labeled_videos/private/held-out/originals` and keep reports and review records in the same private tree.
2. Have two reviewers label the footage without seeing Alibi's results or each other's labels. Record exercise, intent, camera view, rep start/turn/end, rep completeness, and any unrelated movement. For each applicable catalog check on each complete rep, record `present`, `absent`, or `unassessable` with a timestamp or interval and a short description of the evidence. A lack of visibility is `unassessable`. Keep candidate observations, such as projected torso tilt, in a separate column from catalog diagnoses they cannot establish.
3. Resolve disagreements before revealing any predictions, using a third reviewer for disputed cases if available. Preserve unresolved disagreements as unassessable and report their number. Sign off the rep count, labels, and whether the video supports at least one catalog check before running the audit. Use `labels.json` for the signed-off count cases with `file`, `sha256`, `actual_exercise`, `selected_exercise`, `reviewed_rep_count`, and `reviewed: true`. Keep the per-rep labels in a private worksheet keyed by filename, reviewed rep number, and catalog ID.
4. Run once on the frozen revision. Join the audit report to the worksheet after the labels are locked. Keep failures and their reasons in the report. A change informed by these clips needs a fresh held-out set for its next independent measurement.

From `backend`, use the configured live provider for the scored coaching run once consent for provider processing is recorded.

```powershell
.\.venv\Scripts\python.exe -m tests.coaching_audit --held-out --out tests/fixtures/labeled_videos/private/held-out/reports/final
```

Add `--controlled` for a local pipeline replay. That mode checks eligibility and deterministic validation without sending frames to the provider. Use the live report to score actual coaching quality.

## Score the frozen run

Count all ten videos in coverage and report the other denominators explicitly. Use both the top fix and other released findings. Match displayed and reviewed rep intervals one-to-one using maximum overlap, with overlap divided by the union of the two intervals of at least 0.5. A finding on an unmatched rep is an attribution failure. Keep results broken down by exercise and view so an average cannot hide a recurring error.

| Measure | Scoring |
| --- | --- |
| Full coaching coverage | Validated coaching results divided by all videos. List limited and rejected results separately, and report coverage within independently coachable footage. A validated result with zero findings counts as full if the available checks supported that conclusion. |
| Fault precision and recall | On the assessable labels, count a match by catalog ID and reviewed rep. Precision is matches divided by assessable published findings. Recall is matches divided by independently present findings, including those missed because the whole set was withheld. Report published findings on unassessable or unmatched reps separately as unsupported. |
| Correct repetition attribution | For published findings with at least one independently present instance of the same ID in the set, report the fraction cited on the correct matched rep. Report unmatched and incorrect rep numbers. |
| Annotation accuracy | A reviewer marks whether the returned frame is in the cited rep and shows the relevant phase, landmarks, and stated evidence. Divide correct frames by returned frames. Also report the number of eligible findings with no frame, and note movement claims that require an interval. |
| Coaching cue usefulness | After independent labeling, a trainer rates each shown cue as useful and actionable, needs revision, or inappropriate. Report each category and the number of cues rated. Flag unsafe, irrelevant, or unsupported advice explicitly. |
| Appropriate withholding | Report the fraction of unassessable checks or reps on which the app withheld the finding. Count unsupported claims separately and list videos withheld despite independently coachable footage. |

Report raw numerators and denominators. Write `unavailable` for metrics with no eligible examples. Check the 8/10 full-coaching target and list every unsupported claim regardless of coverage. Record exact rep counts across all ten, accuracy among displayed counts, and count coverage alongside the coaching metrics.
