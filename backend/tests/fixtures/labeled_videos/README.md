# Manual real-video regression

Put the ten original MOV files in `private/originals/`. If you need another copy, download the originals
from the [supplied private Drive folder](https://drive.google.com/drive/folders/1MhQUceEBAtMZiqwpalZnsBMyzJVrub-g).
Keep the original names and bytes. The runner verifies SHA-256 before creating temporary upload-encoded
copies for analysis. The `private/` directory and raw video files are ignored by Git.

Review `labels.json` against the videos in a video player. Every recording needs one row with the actual
exercise selected and at least one row with a deliberately incorrect selection. For each row:

- Set `actual_exercise` and `selected_exercise` to the existing exercise IDs in `app/lifts.py`.
- Set `expected_status` to `analyzed` or `unanalyzable`. Use `reps: 0` when the result should withhold
  analysis, including an incorrect exercise selection. For analyzable sets, count complete repetitions.
- Set `expected_faults` and `forbidden_faults` to arrays of IDs from `app/faults.py`. The expected array
  lists the observable faults to confirm and cite. Include explicit negatives in the forbidden array.
  Use `[]` when the reviewer confirms there are no entries for that field. An unexpected citation fails
  even when it is absent from the forbidden array.
- Record an approved footage count in `reviewed_rep_count` on the primary row. Set `reviewed` to `true`
  only after the entire case is verified. Pending labels use `null` where no decision has been made.
  Keep the SHA-256 unchanged during review.

The most ambiguous clips need particular attention. `IMG_7829.MOV` appears to show a bench set with
gear obscuring the lifter, and `IMG_8242.MOV` appears to show three bodyweight squat cycles with feet
out of frame. `IMG_8250.MOV` shows three unloaded hinges starting from standing. Confirm the intended
exercise category and whether visibility supports a result. `IMG_8251.MOV` appears to show an unloaded
bench-press motion partially hidden by a chair. These clips still need expected outcomes and fault
labels. The reviewer confirmed `deadlift` for `IMG_8250.MOV`.

With the backend virtual environment active, run from `backend/`:

```bash
python -m tests.real_video_regression
```

The pose model defaults to `backend/models/pose_landmarker_full.task`. Use the existing
`scripts/download_pose_model.sh` or set `POSE_MODEL_PATH` to an existing `.task` file. The command exits
nonzero for missing, corrupt or unreviewed fixtures, a skipped case, or any failed assertion. The JSON
and Markdown reports are saved in `private/reports/`. Every case requires the exact expected rep count.
Reported rep accuracy counts only primary analyzable cases. Reported exercise accuracy includes both
classification and mismatch rejection for analyzable recordings.

The rep counts in the reliability brief were signed off on November 27, 2026. To evaluate those counts
while the other labels are pending, run:

```bash
python -m tests.real_video_regression --counts-only
```

Reports in `private/reports/counts/` compare the internal measured count with the reviewed footage
count and show whether the app returned or withheld it. Exercise, fault, and expected outcome metrics
require the full review.

For a manual live coaching check, set `LLM_PROVIDER`, `LLM_MODEL`, and `LLM_API_KEY` to the release
provider settings and run the same command with `--live`. Add `--private-feedback` with a path inside
`private/` to save final coaching text for human review. The live run sends sampled frames to the
configured provider, so confirm participant consent for that use. Review the coaching text for grounded
claims using the video and the reviewed labels. The structured report checks fault citations and records
validation attempts without including coaching text or frames. Keep originals and private feedback local.
