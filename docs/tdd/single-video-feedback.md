# Single-video feedback, fuller results, and a video pose overlay

Stories: US-17 / [#19](https://github.com/radwnkhn/LLMsInSWEProject/issues/19), US-10 /
[#12](https://github.com/radwnkhn/LLMsInSWEProject/issues/12), and US-11 /
[#13](https://github.com/radwnkhn/LLMsInSWEProject/issues/13).

## Requested behavior

The original [Alpha PR #31](https://github.com/radwnkhn/LLMsInSWEProject/pull/31) analyzes one video.
[PR #32](https://github.com/radwnkhn/LLMsInSWEProject/pull/32) added optional comparisons, but the History
screen emphasized selecting two uploads. The user identified History as the confusing step and also
requested more feedback and visible points and lines on the video.

- Every History entry opens individually through View feedback (or View progress / View analysis).
- Comparison is a separate action that reveals its selection controls. Cancel and lift changes clear it.
- Results keep one main fix and cue, and show the validated explanation, other findings, their measured
  evidence and saved thresholds, and a per-rep measurement table.
- New analyses save a compact pose timeline; the video draws joint points and body connections while
  playing or seeking. Users can turn the overlay off. Missing or uncertain poses are not drawn.

## Tests first

| Change | Initial failure | Evidence |
| --- | --- | --- |
| Individual History actions and optional comparison | Four tests failed against the original component | [History red](red-single-video-feedback.txt) |
| Pose persistence and measurement-backed details | Nine tests failed: missing overlay builder and result fields | [Backend red](red-video-feedback-backend.txt) |
| Detailed results and rendering | Four UI tests failed; the rendering tests could not load the missing module | [Frontend red](red-video-feedback-frontend.txt) |
| More useful coaching explanation | Missing prompt instruction | [Prompt red](red-feedback-explanation.txt) |

The existing US-20 selection tests now enter comparison mode first; the filter test checks that changing
lifts leaves that mode. The US-21 deletion regression also explicitly enters comparison mode. Their
selection, lift restrictions, deleted-item handling, and comparison-result assertions are preserved.
The old US-10/14 tests for collapsed findings now check visible findings, as requested by the user.
These are AI-authored changes; no tests are marked manual.

## Implementation

The backend saves pose points in the existing analysis result JSON, so no migration or additional
storage object is needed. Landmarks are sampled at 10 Hz, bounded to 601 samples, and rounded to keep
responses compact. Normalized coordinates follow the stored video's timeline. Invalid coordinates,
low confidence and out-of-frame joints are omitted; empty frames clear previously visible skeletons.
The existing ownership checks and analysis/account deletion cover the saved overlay too.

The player uses video-frame callbacks (with animation-frame fallback), interpolates adjacent samples,
redraws on seeks and metadata loading, and cancels callbacks and event listeners when hidden or unmounted.
The canvas scales to the video's intrinsic dimensions and does not intercept video controls.

Extra findings still come only from validated output. Evidence carries the measurement and threshold
from that analysis's fault catalog. The rep table excludes checks that could not be measured.
The provider prompt requests a useful explanation of the observed movement, priority fix and next-set
focus, while retaining the existing validation and correction loop.

Earlier saved analyses remain readable. They have no pose timeline unless analyzed with this version;
their existing video and feedback still open normally. Browser tests use synthetic poses and a mocked
provider; they verify drawing and synchronization rather than human-pose accuracy.

The first browser run could not launch because the updated Playwright package required Chromium
revision 1248. The matching headless browser was installed into the ignored local cache before rerunning.

## Verification

| Check | Result |
| --- | --- |
| Full local backend | 789 passed, 42 skipped (disposable Postgres / labeled real-video fixtures required) |
| Full frontend | 245 passed |
| Full browser suite | 34 passed, 1 skipped (deployed-site check) |
| TypeScript and lint for changed components | Passed |

- [Full backend run](green-video-feedback-backend.txt)
- [Full frontend run](green-video-feedback-frontend.txt)
- [Browser run](green-video-feedback-e2e.txt): one upload, feedback, visible canvas pixels, seeking,
  playback, overlay toggle, reopening from History, comparison and deletion.
- TypeScript and lint checks for the changed components.
