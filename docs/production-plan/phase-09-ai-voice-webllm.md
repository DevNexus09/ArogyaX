# Phase 9 — Arogya AI · Voice Input & Optional In-Browser LLM

**Branch:** `phase-09/ai-voice-webllm`
**Goal:** Bangla/English speech input (offline on capable devices, online with consent, typed fallback always) and an opt-in tiny in-browser LLM that only rephrases approved text.
**Depends on:** Phase 8 merged.
**Exit criteria:** ASR benchmark + ADR-0006; offline ASR works on at least one real mid-range Android or laptop; online ASR with consent; transcript always editable; WebLLM rephraser behind capability check with guardrail validation (or dropped by ADR-0007 if quality is poor).

> **Honest expectation (from the proposal):** offline Bangla ASR in a browser may not be good enough on low-end phones. The plan measures it and the UI degrades gracefully. Do not promise offline voice for all devices.

## Start
```bash
git switch main && git pull --ff-only
git switch -c phase-09/ai-voice-webllm
```

---

### - [ ] Task 9.1 — ASR benchmark (decision gate G7)

**🧑 You do first (manual)**
1. Download the **Common Voice Bengali** dataset (accept the terms on the Common Voice / Mozilla Data Collective site yourself) → put the archive in `ml/data/raw/commonvoice_bn/`.
2. **Record 40–50 symptom sentences** yourself and 2–3 other people (phone voice recorder, quiet + noisy places, Bangla and Banglish/English): save as `ml/data/asr_eval/owner/<id>.wav` + `transcripts.tsv` (exact transcript). Get consent from the speakers; no names in files.

**🤖 Prompt for Claude Code**
````text
Task 9.1 — ml/src/arogya_ml/asr/. Allowed deps (train group): jiwer, soundfile, librosa, transformers, faster-whisper (optional).
- Build eval set: 300 clips sampled from the Common Voice bn TEST split (seeded; store list of clip ids + sha256 in ml/data/asr_eval/MANIFEST.json, not the audio) + owner recordings.
- Text normalization for scoring (Bangla punctuation/danda removal, digits, NFC) — reuse normalizer 5.3.
- Candidates:
  offline-browser: whisper tiny/base/small multilingual (ONNX via transformers.js-compatible exports on the HF Hub, e.g. onnx-community/* builds) and any Bengali fine-tuned Whisper small/base checkpoints available on the HF Hub (list with links; check licenses), quantized q8/q4;
  online-server: Groq whisper-large-v3 (and -turbo) via API; faster-whisper large-v3 on the owner's GPU (for the self-host option).
- Metrics: WER and CER per subset (CV bn, owner Bangla, owner Banglish/English), RTF/latency (browser candidates measured in Node with onnxruntime-node as a proxy + real-device check in Task 9.2), model download size.
- Downstream metric: run the NLP pipeline on ASR transcripts of owner symptom sentences → symptom F1 vs gold (what matters to the assistant).
- Report ml/reports/asr_benchmark.md + recommendation for (a) offline model or "offline voice disabled", (b) online provider.
Smoke test with 5 clips; give me the full command.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
cd ml && uv run arogya-ml asr benchmark && cd ..
```
Decide → *"Write ADR-0006: offline ASR = <model or disabled>, online = <provider>."*

**🔀 Git**
```bash
git add -A
git commit -m "ml(asr): Bangla/English ASR benchmark with downstream symptom F1 and ADR-0006"
git push -u origin phase-09/ai-voice-webllm
```

---

### - [ ] Task 9.2 — Voice capture + offline ASR in the browser

**🤖 Prompt for Claude Code**
````text
Task 9.2 — frontend/src/ai/asr/. Uses @huggingface/transformers (already a dep) for Whisper per ADR-0006.
- recorder.ts: getUserMedia mono → AudioWorklet (or MediaRecorder + decode) → 16 kHz Float32 PCM; max 30 s; level meter; silence auto-stop (1.5 s below threshold after speech).
- asr.worker.ts: loads the offline ASR model from AssetStore (add as OPTIONAL bundle item "asr_offline" — not part of the default AI download; separate consent with size), transcribe(pcm, language: "bn"|"en"|auto) → {text, chunks?, ms}.
- Capability gate: deviceMemory ≥ 4 (if available), WASM SIMD, measured warm-up RTF ≤ 1.5 on a 5 s sample; else mark offline voice unsupported on this device (stored) and hide the offline option.
- UI: mic button in the chat composer → recording sheet (big stop button, timer, level), then transcript placed INTO the textarea for editing (never auto-send); language toggle bn/en; clear error states (permission denied → explain; unsupported → "Please type — voice needs internet on this device").
- Track "transcription correction rate" locally (edit distance between transcript and sent text) for the evaluation report — stored only on device; exported in diagnostics.
Tests: recorder resampling unit test; gate logic; UI states (mock worker). Dev page /dev/asr-bench to measure RTF on a real phone.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
- On your phone (through `make share` — HTTPS is needed for the microphone and service worker): install the voice pack, go offline, speak 10 sentences; note RTF from `/dev/asr-bench` in the ADR.
```bash
make fe-test
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(voice): microphone capture, capability-gated offline Whisper ASR and editable transcripts"
git push
```

---

### - [ ] Task 9.3 — Online ASR endpoint with consent

**🤖 Prompt for Claude Code**
````text
Task 9.3 — online speech.
Backend: POST /api/v1/assistant/transcribe (multipart audio ≤ 30 s / 2 MB; webm/ogg/wav, validate magic bytes; language hint) — requires consent voice_server; rate limit 10/min; provider per ADR-0006: Groq audio transcription (OpenAI-compatible /audio/transcriptions, key GROQ_API_KEY — Groq is used for voice only, not for answers) with optional self-host fallback (faster-whisper server on the owner PC behind the same tunnel/bearer pattern as Ollama — config in llm_settings-like table asr_settings, admin page section). Audio is never stored; processed in memory; llm_calls-style metrics without content.
Frontend: ASR mode resolver: offline model available & supported → offline (default when offline); online + consent voice_server → server (default when online, user can prefer offline); else typed only. Consent card for voice_server on first use.
Tests: size/type validation, consent required, provider fallback (mocked), resolver matrix.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make check
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(voice): consented server transcription endpoint with provider fallback and mode resolver"
git push
```

---

### - [ ] Task 9.4 — Optional in-browser LLM rephraser (decision gate G8)

**🧑 You do first**
- Test on your devices whether WebGPU is available (`chrome://gpu`). Most low-end phones won't have it — that's fine; the feature is optional.
- After the quality check: decide keep or drop → ADR-0007.

**🤖 Prompt for Claude Code**
````text
Task 9.4 — frontend/src/ai/webllm/. Allowed dep: @mlc-ai/web-llm. Read design §6.10.
- Capability: navigator.gpu present and adapter.limits sufficient; RAM heuristic; otherwise feature hidden.
- Opt-in download in Settings → "Smarter offline replies (experimental)" showing size; uses WebLLM's cache.
- rephrase(input: {templateText, passages[], replyScript, userQuestion}) → prompt instructs to rewrite ONLY using given text, same language, ≤ 120 words, no new facts; output → TS validate_answer (8.3) with citations = passage ids the composer passed; on violation or > 8 s → use original template composition.
- Never used in emergency mode or for screening results (those are fixed templates).
- Quality check script: run 40 RAG eval questions through offline compose + rephrase in a Playwright browser with WebGPU (owner's machine) → docs/evaluation/webllm_check.md with original vs rephrased side by side + validator pass rate; candidates: 2–3 small instruct models from WebLLM's prebuilt list (0.5–1.5B; list them).
Tests: gating, fallback on violation/timeout, never-in-emergency rule.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make fe-test
cd frontend && pnpm exec playwright test e2e/webllm-check.spec.ts --headed && cd ..   # on a WebGPU machine
```
Read `webllm_check.md` with the doctor if possible → keep or drop (ADR-0007). If dropped, Claude Code removes the UI entry and the dependency in the same task before commit.

**🔀 Git**
```bash
git add -A
git commit -m "feat(ai): optional WebGPU in-browser rephraser with guardrails and ADR-0007"
git push
```

---

## Finish Phase 9
```bash
git add docs/CHANGELOG.md && git commit -m "docs: changelog for phase 9" && git push
gh pr create --base main --head phase-09/ai-voice-webllm --title "Phase 9: Voice input and optional in-browser LLM" --web
gh pr checks --watch
gh pr merge --squash --delete-branch
git switch main && git pull --ff-only
git tag -a phase-09 -m "Phase 9 complete: voice" && git push origin phase-09
```
