# Real-video regression TDD

| Step | Local result |
| --- | --- |
| Red | A bench selection mismatch surfaced as `no reps`, and absent or unassessable knee cave passed when mentioned only in the explanation. Follow-up tests reproduced hidden landmarks changing lift classification, a long deadlift setup resembling a bench press, and standing after bench raising the rep threshold. A test also identified a legitimate visibility explanation that the initial prose check rejected. |
| Green | 132 focused backend tests passed. They cover the production fixes, empty or unreviewed labels, missing or altered originals, exact counts, and rejection of unsupported reports. Seven tests outside the selected backend checks were deselected. |
| Full manual evaluator | Preflight still exits 1 because fault labels and expected outcomes remain pending. |
| Signed-off rep counts | The count run evaluated all ten originals against 40 signed-off reps. Two clips matched exactly, three displayed a different count, and five withheld a count. The internal exact-count result was 2/10. |

The production correction loop and measurements-only fallback are exercised by sending controlled bad
replies against actual video measurements after the reviewed dataset passes preflight. The existing
validator tests retain their synthetic cases for conditions such as safety prioritization and specific
unmeasurable faults. Catalog phrase checks in coaching text cover recognized phrases. Human review of
the live output covers phrasing that those checks cannot reliably recognize.

An unscored diagnostic decoded and ran MediaPipe on all ten originals. A follow-up replay correctly
classified `bench_daksh.mov` and `IMG_7833.MOV` after the classification fixes, and rejected the
intentionally incorrect selections. Rep counts still differed from the visual drafts in those clips
(six versus a provisional four for the bench, and two versus a provisional four for the deadlift).
`deadlift_daksh2.mov` also returned four against a provisional five. The draft labels were preserved.

After the user's sign-off, four focused tests verified that count-only review accepts signed footage
counts, requires one for each fixture, tracks when a matching measurement is withheld, and detects
conflicts between signed counts and full-case expectations. All 20 focused tests passed. The private
count report lists expected, measured, and displayed counts for each clip.
