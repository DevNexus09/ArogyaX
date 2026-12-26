# ADR-0002 — Base model for intent and symptom recognition: Multilingual MiniLM-L12

## Status
Accepted

## Date
2026-12-26

## Context
- **Task 5.7, gate G3.** Decision **D1** needs one small multilingual encoder for intent and entities, run as int8 ONNX in the browser and on the server.
- Selection criteria (design §6.4): macro-F1 on the test set, F1 per language, int8 file ≤ 130 MB, browser p95 ≤ 300 ms on a mid-range Android.
- Evidence: [`ml/reports/nlp_benchmark_2026-12-25.md`](../../ml/reports/nlp_benchmark_2026-12-25.md). 4 candidates × 3 seeds, 9,507 synthetic training rows, 313 test rows.
- **The test set was written by an LLM, not by hand.** The scores compare the candidates. They are not the accuracy on real patients, and are likely too high.

## Options

| | minilm | distilmbert | mmbert-small | xlmr-base |
|---|---|---|---|---|
| Intent accuracy | 0.823 | 0.807 | 0.840 | **0.856** |
| Intent macro-F1 | 0.783 ± 0.022 | 0.767 ± 0.015 | 0.801 ± 0.008 | **0.819 ± 0.015** |
| Weakest language, intent macro-F1 | 0.696 (Banglish) | 0.727 (English) | 0.758 (Banglish) | **0.799 (Banglish)** |
| Entity F1 | 0.471 | 0.443 | 0.513 | **0.530** |
| Final symptom list F1 | 0.568 | 0.556 | 0.568 | **0.582** |
| Emergencies recognised (seed 0) | 21/38 | 18/38 | 26/38 | **28/38** |
| int8 size | **118 MB** | 135 MB | 142 MB | 278 MB |
| p95, one Colab CPU thread | **37 ms** | 56 ms | 76 ms | 121 ms |
| Licence | MIT | Apache-2.0 | MIT | MIT |

### Option A — minilm (`microsoft/Multilingual-MiniLM-L12-H384`)
- Pros: the only candidate under 130 MB; the fastest.
- Cons: weakest on Banglish; recognises fewer emergencies than mmbert-small and xlmr-base.

### Option B — mmbert-small (`jhu-clsp/mmBERT-small`)
- Pros: better on Banglish, entities and emergencies.
- Cons: 12 MB over the limit; about twice as slow.

### Option C — xlmr-base (`FacebookAI/xlm-roberta-base`)
- Pros: best scores.
- Cons: more than twice the size limit; the slowest.

### Option D — distilmbert (`distilbert/distilbert-base-multilingual-cased`)
- Cons: over the limit, and behind minilm on most scores.

## Decision
**Option A, minilm.** It is the only candidate that meets the size limit, it is the fastest, and its final symptom list is as good as mmbert-small's. Its intent macro-F1 is 0.018 below mmbert-small, which is within the spread between seeds.

Pinned model and tokenizer revisions: `ml/config/candidates.yaml`.

## Consequences
- **The benchmark is older than the fixes of 2026-12-25** (symptom wording, scoring of unnamed symptoms, 609 rows relabelled as emergencies). The candidates were not compared again on the new data. Task 5.8 trains minilm on it and gives the first scores after the fixes.
- **No candidate reached the phase 5 target of 0.90 intent accuracy.** If minilm misses a target in Task 5.8, stop and decide with the owner, as the phase file says.
- The model never decides urgency. The red-flag rules run first, on every message.
- Phone speed is not measured yet. It must be checked against the 300 ms target on a real mid-range Android.
- No new dependency.
- **Revisit** if minilm still misses many emergencies or stays weak on Banglish after Task 5.8. First alternative: mmbert-small, with a smaller vocabulary to get under 130 MB (not tried).

## Owner sign-off
- [ ] Approved by owner — name, date
