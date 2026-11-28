# Withheld rep counts in the real-video regression set

The review compares the ten signed-off rep counts with the production FFmpeg, MediaPipe and analysis pipeline. Each counting judgment comes from inspecting the original recording alongside the pose trace. Exercise and form labels await separate approval.

## Five previously withheld counts

| Recording | Expected | Previous measured → displayed | Rejection condition and recording evidence | Judgment and action |
| --- | ---: | --- | --- | --- |
| `IMG_8242.MOV` | 3 | 0 → withheld | `BODY_NOT_VISIBLE`. The full-body check failed in 427 of 433 frames. The side recording cuts off the feet, with confident ankles in about 1% of frames. The shoulders, hip and thigh track through three clear cycles from 4.8 to 12.3 seconds. | Unjustified for counting. The squat phase check now uses the visible thigh and pelvis through three complete cycles. It displays 3 with form feedback withheld. |
| `IMG_7832.MOV` | 4 | 0 → withheld | `NO_REPS`. The body visibility check passed and the `angled` camera classification was reasonable. The low angle and rack affected the projected knee angle, so the existing 150° standing threshold and return check could not separate the four squats. Tracking broke when the lifter approached the camera after the set. | Unjustified for counting. The same thigh and pelvis check verifies four standing-to-standing cycles in the stable recording span, from 5.9 to 19.6 seconds. It displays 4 with form feedback withheld. |
| `IMG_7829.MOV` | 5 | 0 → withheld | `BODY_NOT_VISIBLE`. The full-body check failed in 919 of 937 frames. The bench rack and near plate obscure the lifter. Plate motion is visible, while only 1 of 421 active-set frames has a confident wrist and only 8 have a confident elbow. | Justified for the pose-based counter. Refilm with the shoulder, elbow and wrist visible throughout the press. |
| `IMG_8251.MOV` | 3 | 0 → withheld | `BODY_NOT_VISIBLE`. The full-body check failed in 376 of 476 frames. A foreground chair blocks the shoulders and elbows during the lying presses. Only 11 of 226 frames in the press window had a recognizable bench posture, and the wrist signal supplied no completed cycles. The detector reported squat from the visible footage, but the visibility rejection occurred before any exercise mismatch check. | Justified for the pose-based counter. Move the foreground chair and frame the full pressing arm and torso. |
| `IMG_8250.MOV` | 3 | 2 → withheld | `BODY_NOT_VISIBLE`. The full-body check failed in 349 of 367 frames. Feet are cropped and the visible movement is a standing-to-standing unloaded hinge. The selected conventional deadlift counter expects floor-to-floor cycles. An unscored diagnostic using the existing Romanian deadlift counter found three hinge candidates and still failed body visibility. | Justified for the selected exercise. Confirm the intended exercise and capture the feet and full hinge on a new recording before using it to assess that selection. |

`BODY_NOT_VISIBLE` means more than half the frames lacked a usable landmark in at least one required group: shoulders, hips, knees or ankles. `NO_REPS` means the visibility check passed and segmentation supplied no accepted intervals.

## Change and verification

The alternate squat path runs only after the regular phase check finds no reps in a suitable view. It requires one continuous track through a majority of the clip, observed thigh rotation and hip flexion, a substantial pelvis drop and a standing return for every cycle. It keeps the existing gap and abrupt scale checks, and withholds the fallback count if tracking breaks an active cycle or separate tracks suggest additional cycles. The normal confidence checks for form feedback and the other lifts still apply. The fallback publishes the verified count without form measurements, fault claims, or a coaching call.

Before the fix, two new tests failed on recoverable cropped and angled views. The added tests also cover a cutoff during the last rep and footage of hip hinges and steps with the ankles cropped.

## Before and after

| Metric | Previous run | After the fix |
| --- | ---: | ---: |
| Exact measured count across all recordings | 5/10 (50%) | 7/10 (70%) |
| Exact count among displayed results | 5/5 (100%) | 7/7 (100%) |
| Analysis coverage, measured by counts displayed | 5/10 (50%) | 7/10 (70%) |
| Justified count rejections | 3 | 3 |
| Unjustified count rejections | 2 | 0 |

The fresh run processed all ten original recordings. It reports three failed count cases for the three withheld clips. The same reviewed labels were used for both runs. The backend suite passed 858 tests with 43 existing skips, the frontend suite passed 250, and the browser suite passed 35 with one existing skip.

Run the count evaluation from `backend`.

```powershell
.\.venv\Scripts\python.exe -m tests.real_video_regression --counts-only --out tests/fixtures/labeled_videos/private/reports/counts-withheld-fix
```
