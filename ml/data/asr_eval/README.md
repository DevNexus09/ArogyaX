# asr_eval/ — speech recognition evaluation set

Purpose: ≈300 Common Voice Bengali test clips (listed by id; audio stays in `raw/`) + 30–50 owner-recorded symptom sentences, for WER/CER benchmarks (Phase 9, design §6.9).
Provenance rule: Common Voice terms are accepted by the owner; keep clip ids + transcripts here and audio checksums in `../MANIFEST.json`. Owner recordings need consent from every speaker.
raw/ and cache/ are git-ignored; this folder is committed.
