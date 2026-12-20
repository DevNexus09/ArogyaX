# Phase 13 — Facility Finder & Medical Cost Estimation (FR-07)

**Branch:** `phase-13/facility-cost`
**Goal:** A verified Dhaka healthcare directory, test and medicine catalogues with dated prices, prescription upload → OCR → item extraction → **mandatory user review** → itemized per-facility cost estimate with missing/uncertain items flagged and source/date shown; offline manual entry with cached, age-warned estimates.
**Depends on:** Phase 12 merged (prescriptions link to catalogue).
**Exit criteria:** 20–40 facilities + catalogues imported with validation reports; OCR path chosen (ADR-0009); extraction accuracy measured on ≥20 sample documents; estimator sums verified by tests; map + distance sort; offline estimates show price age.

## Start
```bash
git switch main && git pull --ff-only
git switch -c phase-13/facility-cost
```

---

### - [ ] Task 13.1 — Facility directory (manual data + import)

**🧑 You do first (manual, ~2 days)**
1. From the **DGHS Facility Registry**, export/copy Dhaka facilities you'll include (public hospitals, major private hospitals, diagnostic centres). Add private diagnostic centres/pharmacies not in the registry from their official websites.
2. For each: name (bn/en), type (hospital, clinic, diagnostic_centre, pharmacy), address, area/thana, phone, website, opening hours, services offered, source URL, date you verified it. Fill the CSV template Claude Code creates.
3. Coordinates: the script geocodes with Nominatim **slowly (1 req/s)** at curation time; you confirm each pin on the map preview (fix wrong ones manually).

**🤖 Prompt for Claude Code**
````text
Task 13.1 — facilities module. Read design §5 Facilities/Pricing, §8.
- ml/data/facilities/facilities_template.csv + validator `arogya-ml facilities validate` (required fields, BD phone format, type enum, Dhaka bounding box for coordinates, verified_on ≤ 1 year, unique names per area).
- `arogya-ml facilities geocode` — Nominatim with a descriptive User-Agent ("ArogyaX-academic-prototype" — no personal email), 1 req/s, cache in ml/data/cache/geocode.json, writes lat/lng + geocode_confidence; never overwrites manually set coordinates (column manual_coords=true). Generates ml/artifacts/facilities_map.html (Leaflet) for owner review.
- Backend: Facility (design §5 + opening_hours jsonb, services[], is_demo, status active|inactive), import CLI `arogyax facilities import --csv` (upsert by external_ref) producing a validation report; admin CRUD API + /admin/facilities page with CSV upload (same validation report UI pattern as Phase 10 prices); facility_admin role can edit only their own facility (proposal role "if enabled" — enable but keep optional).
- Public API: GET /api/v1/facilities?type=&q=&near=lat,lng&radius_km=&service= (distance via haversine in SQL; sort by distance), GET /{id}. Offline: directory cached in Dexie (small) with fetched_at.
Tests: validator, import upsert, geo distance ordering, facility_admin scope.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
cd ml && uv run arogya-ml facilities validate && uv run arogya-ml facilities geocode && open artifacts/facilities_map.html && cd ..
cd backend && uv run arogyax facilities import --csv ../ml/data/facilities/facilities.csv && cd ..
make be-test
```

**🔀 Git**
```bash
git add -A
git commit -m "data(facilities): verified Dhaka facility directory, geocoding, import and search API"
git push -u origin phase-13/facility-cost
```

---

### - [ ] Task 13.2 — Test & medicine catalogues with dated prices (manual data)

**🧑 You do first (manual, ~2–3 days)**
1. **Tests (~50):** CBC, FBS, RBS, 2hABF, HbA1c, lipid profile, serum creatinine, SGPT/ALT, urine R/E, chest X-ray, ECG, ultrasound whole abdomen, TSH, dengue NS1, Widal, blood grouping, etc. For each, collect prices at the facilities from their **published price lists** (websites/boards/phone). Record source + date per price.
2. **Medicines (~50–100 common brands):** brand, generic, strength, form, manufacturer, pack size, **MRP** (from the pack/DGDA list/pharmacy — read by hand; do not scrape sites whose terms forbid it). Record source + date.
3. Add common **abbreviations/synonyms** you see on real prescriptions (e.g. "Napa 500", "Tab. Seclo 20", "S. Creatinine", "USG W/A").

**🤖 Prompt for Claude Code**
````text
Task 13.2 — catalogues. Read design §5 (tests, medicines, facility_test_prices) and Global Constraints (price source/date).
- CSV templates + validators: tests.csv (code, name_en, name_bn, synonyms |-sep incl. abbreviations, category, sample_type, fasting_required), medicines.csv (id, brand, generic, strength, form tab|cap|syrup|inj|cream|drop|other, manufacturer, pack_size, mrp_paisa, unit_price_paisa (derived), source, observed_on), facility_test_prices.csv (facility_ref, test_code, price_paisa, source, observed_on), medicine availability optional (facility_ref, medicine_id) — pharmacies.
- Import CLIs + admin CSV upload (validation report: unknown codes, stale prices > 180 days flagged, price outliers > 3× median flagged for review).
- Price history retained (append-only rows; "current" = latest observed_on).
- API: GET /api/v1/catalog/tests?q=, GET /api/v1/catalog/medicines?q= (search across brand/generic/synonyms with pg_trgm similarity), GET /api/v1/catalog/version (for offline cache refresh). Offline Dexie cache of catalogues + current prices with fetched_at.
- Prescription builder from 12.5 gains medicine/test autocomplete from the catalogue (stores medicine_id/test_id when picked).
Tests: validators, trigram search ranks "napa" → Napa 500, outlier flagging, history semantics.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
cd backend && uv run arogyax catalog import --tests … --medicines … --prices … && cd ..
make be-test
```

**🔀 Git**
```bash
git add -A
git commit -m "data(catalog): test and medicine catalogues with dated facility prices and trigram search"
git push
```

---

### - [ ] Task 13.3 — Upload & OCR pipeline (decision gate G10)

**🧑 You do first**
- Build an evaluation set of **20–30 documents**: (a) prescriptions issued by ArogyaX itself (Phase 12 PDFs, printed and photographed), (b) typed sample prescriptions you create, (c) a few real handwritten ones **only with consent and fully de-identified** (cover patient name). Put them in `ml/data/raw/rx_eval/` (git-ignored) with a ground-truth JSON per file (Claude Code gives the format).
- After the benchmark: choose the OCR path → ADR-0009.

**🤖 Prompt for Claude Code**
````text
Task 13.3 — documents module. Allowed deps: pytesseract, opencv-python-headless, pypdfium2 (PDF → image), python-magic. Dockerfile: install tesseract-ocr + tesseract-ocr-ben + tesseract-ocr-eng.
- Upload: POST /api/v1/documents (multipart, ≤ 10 MB, JPEG/PNG/WebP/PDF ≤ 5 pages, magic-byte check, EXIF stripped, re-encoded; stored in S3 under user prefix; DocumentUpload row SyncMixin owner) ; rate limit 10/hour.
- OCR: preprocessing (grayscale, deskew via minAreaRect, adaptive threshold, denoise, upscale small images) → Tesseract (ben+eng, psm 6 and 4, pick higher mean confidence) → lines with confidence.
- Optional vision-LLM path (ADR-dependent): same LLMRouter with an image-capable model (e.g. the `openrouter:nvidia/nemotron-3.5-super-vl:free` route already in LLM_ANSWER_ROUTES, a Gemini route, or a vision model on Ollama on the owner PC) prompted to transcribe items as JSON {lines:[…]} — only with consent online_ai, image scrubbed of the top header region? (no — send whole image; disclose in consent text). Result goes through the SAME extraction + user review.
- Benchmark `arogyax ocr benchmark --dir ml/data/raw/rx_eval`: CER per doc type, item-level recall after extraction (Task 13.4 parser), latency; compare Tesseract vs vision LLM. Report docs/evaluation/ocr_benchmark.md.
- Run OCR async-in-request with 30 s timeout (small scale); store raw_text + lines in document_extractions.
Tests: upload validation (bad magic bytes, oversized, too many pages), EXIF stripped, preprocessing deterministic on fixture images, OCR smoke on a generated printed image.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make be-test
cd backend && uv run arogyax ocr benchmark --dir ../ml/data/raw/rx_eval && cd ..
```
Decide → *"Write ADR-0009: OCR = Tesseract only / + vision LLM for handwriting (consented)."*

**🔀 Git**
```bash
git add -A
git commit -m "feat(documents): secure uploads, OCR preprocessing with Tesseract, optional vision LLM, ADR-0009"
git push
```

---

### - [ ] Task 13.4 — Item extraction & catalogue matching

**🤖 Prompt for Claude Code**
````text
Task 13.4 — extraction (backend/app/modules/documents/extract.py). Allowed dep: rapidfuzz.
- Line classifier (rules): medicine lines (prefix Tab./Cap./Syp./Inj./ট্যাব, strength pattern \d+\s?(mg|mcg|ml|g), dosing pattern like 1+0+1 / ১+০+১, duration "x 7 days"/"৭ দিন"), test lines (match against test synonyms/abbreviations, "Investigation:/Adv:" sections), ignore lines (header, doctor info, patient info, dates, signatures).
- Parse medicine line → {raw, brand_guess, strength, form, dose_pattern (as text only — we never interpret or alter doses), duration_days?, quantity?}. Quantity estimate = dose_pattern sum × duration when both are clear, else null (user enters).
- Match: medicines by rapidfuzz WRatio over brand+strength+form and generic; tests over name+synonyms; top 3 candidates with scores; confidence = high (≥ 90 and unique), medium, low/unmatched.
- Output DocumentExtraction.items_json = [{line_no, raw, kind, candidates[], selected (top if high else null), quantity, confidence}].
- Evaluate on ml/data/raw/rx_eval ground truth: item recall/precision, matching accuracy@1/@3 → docs/evaluation/extraction_eval.md.
- Also: ArogyaX-issued prescriptions (Phase 12) can be imported DIRECTLY from Records without OCR (structured items with medicine_id/test_id) — 100% accurate path.
Tests: table-driven line classification (≥40 lines incl. Bangla), parsing, matching, quantity calc, never-modifies-dose test.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make be-test
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(documents): prescription line parsing and fuzzy catalogue matching with evaluation"
git push
```

---

### - [ ] Task 13.5 — Review & correct UI + offline manual entry

**🤖 Prompt for Claude Code**
````text
Task 13.5 — /costs feature, step 1–2.
- Entry options: upload photo/PDF (camera capture on mobile), pick an ArogyaX prescription/test request from Records, or manual entry (works OFFLINE using the cached catalogue search in Dexie — MiniSearch over medicines/tests).
- Review screen (mandatory before any estimate): list of extracted items with the original image crop/line text beside each, confidence badge, candidate dropdown, edit quantity, remove item, add missing item; low-confidence items must be explicitly confirmed (checkbox) before "Calculate". Banner: "Check every item against your prescription. ArogyaX does not change doses."
- Confirmed list saved (document_extractions.confirmed_items_json via API online; offline manual lists saved locally as cost_lists PATIENT_EDITABLE synced table).
Component tests + Playwright: upload fixture image → review → confirm; offline manual entry.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make check
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(costs): mandatory extraction review UI, prescription import and offline manual entry"
git push
```

---

### - [ ] Task 13.6 — Cost estimator, facility comparison & map

**🤖 Prompt for Claude Code**
````text
Task 13.6 — estimates. Allowed deps: leaflet, react-leaflet. Read proposal §4.5 and Global Constraints (source/date, age warning).
- Pure estimator (shared logic: implement in TS for offline use, and in Python for the API — with shared fixtures content/fixtures/costs/cases.jsonl): estimate(items, facilities, prices, medicines, opts{near?, radius_km?}) → per facility {facility, lines: [{item, unit_price_paisa, qty, subtotal_paisa, source, observed_on, status: priced|missing|stale (> 90 days)}], total_known_paisa, missing_count, stale_count, coverage_pct, distance_km} ; medicines priced by MRP (facility-independent) and listed once in a "Medicines (MRP)" section; tests per facility. Integer paisa math only; totals verified in tests.
- Sorting: best coverage then lowest known total then distance; never rank a facility with missing items as "cheapest" without a "+ N items not priced" label.
- API POST /api/v1/costs/estimate (online, current prices). Offline: TS estimator over cached data with banner "Prices last updated <date> (N days ago) — may have changed" when cache age > 7 days.
- UI: summary (cheapest full-coverage option, range), facility cards with itemized breakdown, sources/dates per line, call/directions links (geo: URI + Google/OSM link), map view with markers (OSM tiles; attribution; tiles not cached offline — show list-only offline), geolocation permission (optional; else choose area).
- Save estimate to Records (synced).
Tests: shared fixtures in both languages; rounding; stale/missing flags; sorting rules.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make check && cd frontend && pnpm test:e2e -g costs && cd ..
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(costs): itemized per-facility cost estimator with source dates, map and offline age warnings"
git push
```

---

## Finish Phase 13
```bash
git add docs/CHANGELOG.md && git commit -m "docs: changelog for phase 13" && git push
gh pr create --base main --head phase-13/facility-cost --title "Phase 13: Facility finder and cost estimation" --web
gh pr checks --watch
gh pr merge --squash --delete-branch
git switch main && git pull --ff-only
git tag -a phase-13 -m "Phase 13 complete" && git push origin phase-13
```
**Upgrade notes:** Dockerfile now includes Tesseract (image size ↑ — check HF build time); facility/catalog imports required per environment.
