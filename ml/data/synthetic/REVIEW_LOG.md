# Review log (decision gate G2)

The owner checks a 5% sample of each batch. A batch passes with label errors in at most 5% of the sampled rows.

| Batch | Date | Rows checked | Label errors | Error rate | Decision (keep / regenerate) | Notes |
|---|---|---|---|---|---|---|
| 1 | 2026-12-24 | 73 | 2 | 2.7% | keep | Claude's review |
| 2 | 2026-12-24 | 73 | 3 | 4.1% | keep | Claude's review |
| 3 | 2026-12-24 | 72 | 8 | 11.1% | repair | Claude's review |
| 4 | 2026-12-24 | 72 | 5 | 6.9% | repair | Claude's review |
| 5 | 2026-12-24 | 72 | 5 | 6.9% | repair | Claude's review |
| 6 | 2026-12-24 | 72 | 3 | 4.2% | keep | Claude's review |
| 7 | 2026-12-24 | 73 | 5 | 6.8% | repair | Claude's review |
| 8 | 2026-12-24 | 72 | 6 | 8.3% | repair | Claude's review |
| 9 | 2026-12-24 | 73 | 8 | 11.0% | repair | Claude's review |
| 10 | 2026-12-24 | 73 | 5 | 6.8% | repair | Claude's review |
| 3 (after repair) | 2026-12-24 | 48 | 2 | 4.2% | keep | new rows |
| 4 (after repair) | 2026-12-24 | 48 | 3 | 6.3% | repair | new rows |
| 4 (after 2nd repair) | 2026-12-24 | 48 | 2 | 4.2% | keep | new rows |
| 5 (after repair) | 2026-12-24 | 48 | 1 | 2.1% | keep | new rows |
| 7 (after repair) | 2026-12-24 | 48 | 2 | 4.2% | keep | new rows |
| 8 (after repair) | 2026-12-24 | 48 | 0 | 0.0% | keep | new rows |
| 9 (after repair) | 2026-12-24 | 48 | 3 | 6.3% | repair | new rows |
| 9 (after 2nd repair) | 2026-12-24 | 48 | 1 | 2.1% | keep | new rows |
| 10 (after repair) | 2026-12-24 | 48 | 0 | 0.0% | keep | new rows |

**Reviewer:** Claude, at the owner's request. Claude also wrote the generator. Owner confirmation: _pending_.

**Repair:** most errors were symptoms in wording the ontology does not have ("ঘুমাতে পারছে না"). That wording was
added to `extra_symptoms` in `synth/config.yaml` and unclear wording is now rejected. All saved rows in all batches
were relabelled with the new rules (129 labels added, 121 rows removed) and part of batch 10 was generated again.
The repair is in place, not a full regeneration. `review_batch_N.csv` shows the rows as they were before the repair.

**Second clean-up (2026-12-24):** every row was searched for known kinds of mistake, then new random rows from all ten
batches were read, and the mistakes found were fixed in all rows before the next sample. 9,507 rows remain.

| Sample (rows not read before) | Rows | Clear label errors | Error rate | Mostly |
|---|---|---|---|---|
| after search 1 | 300 | 13 | 4.3% | many kinds |
| after search 2 | 300 | 6 | 2.0% | "since morning" not labelled |
| after search 3 | 150 | 5 | 3.3% | sleep problems not labelled |
| after search 4 | 200 | 7 (9 with borderline rows) | 3.5% (4.5%) | single, unrelated mistakes |

The mistakes from the last sample were fixed too, but no new sample was read after that. The samples are small, so the
differences between them are not proof of improvement. Expect about 2-5% of rows to have a label error.

**Known limit:** the remaining mistakes are mostly missing labels on rare or misspelled wording ("weigtdropped"). In
nutrition questions, "weight gain" as a goal can be labelled as a symptom; the four found were fixed by hand.

**Emergency labels (2026-12-25):** 609 rows changed from `report_symptom` to `emergency`, because their symptoms fire an
emergency rule of `content/safety/rules.json`. Before, "face drooping" was an emergency in one row and an ordinary report in
the next. New rows get the same rule (`triage_intent`). Rows that ask for urgent help without firing a rule stay
`emergency`. Not covered: rules that need an age in years. Doctor confirmation of the rule: _pending_.
