# ml/data/

Every dataset ArogyaX trains or evaluates on. Design reference: `docs/production-plan/00-design.md` §6.3.

- `MANIFEST.json` — `{ "relative/path": "sha256" }` for every downloaded or frozen file. Verify with `uv run arogya-ml data verify`. Add an entry whenever a file is downloaded or frozen.
- `raw/` and `cache/` are **git-ignored** (large or licence-restricted). Everything else here is small and committed.
- Never put real patient data in this folder.

## Utterance format (`synthetic/batch_NN.jsonl`, `test_handwritten/*.jsonl`, `test_llm/*.jsonl`)

One JSON object per line, UTF-8, Unicode NFC. `start`/`end` are Python string offsets, end exclusive.

| Field | Meaning |
|---|---|
| `id` | `syn-<batch>-<slot>`, or `<source>-<line of raw_utterances.txt>` in a test set |
| `text` | the message, after noise |
| `lang` | `bn`, `en`, `banglish`, `mixed` |
| `intent` | one of the 14 intents in the design, §6.1 |
| `entities` | `[{start, end, label, code, negated}]`; `code` and `negated` only on `SYMPTOM` |
| `duration_days` | optional; missing when there is none or the patient is vague ("onek din dhore") |
| `severity`, `frequency` | optional; `mild/moderate/severe`, `rare/sometimes/often/constant` |
| `reply_to` | optional; template id of the question an `answer_*` message replies to |
| `noise` | optional; names of the typing noise applied |
| `source` | `synthetic`, `handwritten` (a person wrote it) or `llm` (an LLM wrote it, see `test_llm/`) |
| `frame_hash`, `generator` | synthetic only: the planned frame, and provider, model, prompt version, temperature, seed |

Labelling rules: a span covers the whole inflected word (`jorer`, not `jor`). A symptom that is a clause (`mukhe ruchi nai`) is one `SYMPTOM` and is not negated. `SEX` marks explicit words only (`meye`, `son`), not relations such as mother. "khub" is `SEVERITY` only right next to a symptom.
