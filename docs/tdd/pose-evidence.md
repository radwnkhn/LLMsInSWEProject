# Pose overlays and annotation evidence

## Root causes

- The local test backend returned a zero-filled frame for every annotation. The coaching pipeline also supplied a black placeholder if no frame loader was available. The renderer correctly painted the skeleton onto the black image it received, then exported the combined PNG. Browser test mode now decodes the underlying uploaded frame. Its landmark scenarios are still simulated and identified as such in new results.
- The analysis path measured landmarks on a sequential decode, then independently sought to the evidence frame without checking that it retrieved the same pixels. It could also read the same evidence frame twice. The old eligibility check used the best confidence from each joint group, even when the required points did not form a coherent side of the athlete or landed on background. Browser drawing lacked decoded geometry and could carry older landmarks through gaps.
- The uploaded file stays available until analysis and PNG generation finish. The renderer copies the BGR source, draws on the copy and converts through RGB for text rendering. A PNG round-trip test checks that unmarked pixels retain the exact source colors. The black reproduction comes from the source image supplied to the renderer.

## Fixes

- Use the same rotation policy for inference and evidence reads. Preserve the original source dimensions and a sampled pixel fingerprint alongside each pose frame. A resize for inference preserves normalized coordinates and does not crop the image. Check position, dimensions and fingerprint when reading evidence. Reuse a checked frame when drawing its annotation. [OpenCV video capture properties](https://docs.opencv.org/4.5.1/d4/d15/group__videoio__flags__base.html)
- Use the existing MediaPipe model's foreground mask, the measurement confidence threshold, plausible joint spacing and neighboring-frame checks to filter high-confidence points that sit off the athlete or jump. For evidence, also require the cited joints to be visible together and the frame index and time to fall within the correct rep. A bilateral wrist-height finding needs both wrists and shoulders. Validate images for cited reps, including measurements shown after a coaching-provider failure. [MediaPipe Pose Landmarker documentation](https://ai.google.dev/edge/mediapipe/solutions/vision/pose_landmarker/python)
- Map normalized landmarks into the rectangle actually occupied by the video. Clear the canvas during seeks, incompatible orientations and gaps in tracking. The browser keeps frame callbacks on the video timeline and draws only eligible points.
- If invalid evidence leaves no supported finding, or an evidence image cannot be read, verified, rendered or stored, publish limited analysis with the reliable count and an explanation. The result omits personalized feedback, the unreliable overlay and the annotation. An independently valid rep can still be cited when another rep's evidence is rejected.

## Before and after

- The timestamped browser-test clip reproduced an annotation with only lines and text on black. After the fix, the same annotation includes the clip’s visible time marker and background. The test frame contains no real athlete. [Annotation example](pose-annotation-before-after.png)
- In the off-athlete regression, a high-confidence joint used to render and could support a finding. After the fix it is omitted from the overlay. If that is the only evidence for the finding, the result keeps the count and suppresses the coaching and annotation. A separate test verifies that a valid rep in the same set remains citable. [Overlay example](pose-overlay-before-after.png)
- Stored analyses need a fresh analysis to generate evidence using these checks. The mask and continuity checks catch clear errors. They cannot independently establish lifter identity when multiple people overlap, or guarantee anatomical accuracy within a silhouette.

## Verification

Replayed ten private originals through MediaPipe with a controlled coaching client, then repeated the three coaching-eligible recordings after refining per-rep suppression. All ten kept their prior result status and displayed count. The replay had 7/10 exact counts, 7/7 correct displayed counts, three full coaching results, four limited results and three rejections. On the oblique bench recording, the projected wrist-height finding went from reps 1–4 to reps 1 and 3. The saved annotation decoded at 720 × 1280 with source video visible.

All 14 pose-evidence regressions passed. The full suites passed 923 backend, 253 frontend and 35 browser tests. The backend retained 43 existing skips, and the browser suite retained its deployed-site check skip.
