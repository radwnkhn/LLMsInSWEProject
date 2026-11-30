# Exercise expansion audit and release report

## Backend integration

- The upload API, picker and history filters accept `bicep_curl`, `push_up` and `lateral_raise`. The filming guides for curls and raises explain that rep counting and form feedback are still being validated.
- `app/measure.py` dispatches the new IDs to `app/upper_body_exercises.py`. It reuses the one-dimensional counter with exercise-specific motion and visibility gates. The camera classifier receives aspect-corrected coordinates for those three IDs. Short gaps of at most 0.20 seconds can support a count only when the surrounding landmarks demonstrate a complete cycle. Turning-point form measures require observed frames around the turn.
- The default and persisted fault catalogs have the same six new checks. Full results, annotated frames, history, and comparisons use the existing saved result and measurement shapes. Comparisons use only the relevant metrics for the selected new exercise.
- `app/pipeline.py` confirms faults from trusted pose frames, validates the coaching reply and builds annotations. The new IDs use the same MediaPipe model, evidence, correction, pain referral and fallback rules. The original five keep their original counting paths, cutoffs and coaching schema.

Apply [the upper-body migration](../../supabase/migrations/20261129000000_upper_body_exercises.sql) before deploying the picker and API together. It extends the lift checks for uploads, analyses, faults and moderation and appends six default fault rows. Existing rows, thresholds and columns are preserved.

Curls are the smallest extension because the visible elbow drives the motion. Push-ups add a floor-level and extended-leg posture check so that a press or a body shift cannot count as a push-up. Bilateral lateral raises require two simultaneously visible arms and a frontal view, making them more sensitive to framing and projection.

## Exercise scope and filming

Use a stationary, level camera and film one lifter from setup through the end of the last rep. Leave room for the hands throughout the motion, and start and end each cycle in the rest position. For curls and lateral raises, framing from the hips up is sufficient when the relevant arms stay in view. Push-ups require a full side view down to the feet.

| ID and scope | Rep signal and camera | Form checks and cues |
| --- | --- | --- |
| `bicep_curl` · standing curl on the visible arm | Side view. Track the hip, shoulder, elbow and wrist on the camera-facing side. Count a flex-and-lower cycle with corresponding wrist travel. Check standing posture when the leg is visible. | Upper-arm angle relative to the torso increases by more than 22° → keep your upper arm close to your side. Finish elbow angle below 150° → lower slowly until your arm is comfortably straight. [ACE bicep curl](https://www.acefitness.org/resources/everyone/exercise-library/70/bicep-curl/) |
| `push_up` · standard floor push-up from the toes | Side view at body height with the near arm and leg visible. Count a descent and return using elbow flexion and shoulder travel, with the wrist and ankle near the same floor level. | Bottom elbow angle above 110° → lower your chest smoothly through a comfortable range. Shoulder–hip–ankle line bends by more than 22° → move your shoulders and hips together. [ACE push-up](https://www.acefitness.org/resources/everyone/exercise-library/41/push-up/) |
| `lateral_raise` · standing bilateral raise | Front view. Keep both shoulders, elbows, wrists and hips in view. Count both upper arms moving out and up together and returning to the sides. The elbow-angle check requires both wrists to be visible at the top. | Lower of the two peak upper-arm elevations below 70° → raise your upper arms toward shoulder height. Smaller elbow angle near the top below 135° → keep a small bend in your elbows. [ACE lateral raise](https://www.acefitness.org/resources/everyone/exercise-library/26/lateral-raise/) |

The cutoffs are application thresholds for projected video measurements. The coaching references support the cue wording.

## Reproducing the footage checks

From `backend/`, with the backend environment active, pass local footage to the manual runner.

```powershell
python -m tests.exercise_preview_video bicep_curl path/to/set.mp4 --pose-model path/to/pose_landmarker_full.task
python -m pytest tests/test_exercise_previews.py -q
$env:ALIBI_EXERCISE_VIDEO_DIR = "tests/fixtures/labeled_videos/private/preview"
$env:POSE_MODEL_PATH = "path/to/pose_landmarker_full.task"
python -m pytest tests/test_exercise_real_video.py -q
```

The footage runner calls the public upload and result endpoints in-process. It uses the upload encoder and actual MediaPipe inference with an in-memory repository and a deterministic coaching client. It prints rep intervals, measured values, cited faults, annotation evidence and the source checksum. Pass `--trim START END` to reproduce a case that uses the app's trim control.

## Release decisions and real-footage evaluation

| Exercise | Release status | Real upload evidence and limitations |
| --- | --- | --- |
| Push-up | Ready for the side-view, standard floor variation | The clear gym clip returned all four visually counted reps and both projected checks, with no faults cited. The research clip `subject_001_push_up_bad_side.mp4` from 3 to 8 seconds returned all three visually counted reps. The validator accepted coaching citing hip misalignment and the projected elbow angle, with an annotation at 4.53 seconds. The oblique Pexels clip and a research clip with interrupted tracking were withheld. [Pexels 4742661](https://www.pexels.com/video/man-doing-a-push-up-at-the-gym-4742661/) · [Research dataset](https://data.mendeley.com/datasets/kgbb3yn47p/3) · [Pexels 5034568](https://www.pexels.com/video/man-doing-push-ups-5034568/) |
| Bicep curl | In-app Preview | `subject_004_bicep_curl_good_side.mp4` from 1 to 18.5 seconds returned the two verified cycles of the visible arm and both projected measurements. A frontal curl was withheld. Another trim returned two reps and withheld one upper-arm measurement. The research dataset's overall form labels leave the specific curl faults unverified. [Research dataset](https://data.mendeley.com/datasets/kgbb3yn47p/3) |
| Lateral raise | In-app Preview | The bilateral Your Move clip and a Pexels group set were withheld for camera angle. A dark, cropped bilateral Pexels clip was withheld for visibility. A range of front-view sets with both wrists visible and independently reviewed form checks is still needed for release. [Exercise video by Your Move](https://ymove.app/free-exercise-videos) · [Pexels 6326796](https://www.pexels.com/video/group-side-lifting-dumbbells-6326796/) · [Pexels 5319088](https://www.pexels.com/video/a-man-working-out-using-dumbbell-5319088/) |

The research clips are from Duddela Sai Prashanth and colleagues, version 3 of *A Multi-View Raw Video Dataset of Seven Fitness Exercises with Good/Bad Form Labels*, under CC BY 4.0. The test uses selected time ranges without editing the source files. Other clips come from Pexels and Your Move under their published terms. Raw clips and review images stay in the ignored fixture directory. [Mendeley Data](https://data.mendeley.com/datasets/kgbb3yn47p/3) · [Pexels license](https://www.pexels.com/license/) · [Your Move licence](https://ymove.app/free-exercise-videos)

For the opt-in tests, save Pexels 4742661 as `pexels-pushup-gym.mp4`, Pexels 5319088 as `pexels-raise.mp4`, and Your Move's studio dumbbell lateral raise as `ymove-raise.mp4`. Keep the original research filenames from `Dataset Exercise-wise.zip`.

## Frozen-exercise regression

The counts-only reports for the original ten videos were byte-identical on branch base `c44253a` and after app integration. Seven clips matched the reviewed count and three were withheld in both runs.

| Existing misses | Reviewed reps | Measured reps | Returned count |
| --- | ---: | ---: | --- |
| `IMG_7829.MOV` | 5 | 0 | Withheld |
| `IMG_8250.MOV` | 3 | 2 | Withheld |
| `IMG_8251.MOV` | 3 | 0 | Withheld |

The existing full labeled runner requires reviewed fault and outcome labels. The counts-only comparison uses the signed-off counts and the returned or withheld result.

All six opt-in real-footage checks passed through the upload API. The database tests exercised the migration and the new uploads, analyses, fault seeds and moderation entries on disposable PostgreSQL.

- Backend suite without a live database or opt-in footage. 978 passed, 59 skipped.
- Focused PostgreSQL, repository and safety suite. 43 passed.
- Frontend suite. 264 passed. TypeScript and lint checks passed.
