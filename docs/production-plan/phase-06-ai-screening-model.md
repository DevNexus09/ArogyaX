# Phase 6 — Arogya AI · Diabetes Risk Screening Model (FR-03)

**Branch:** `phase-06/ai-screening-model`
**Goal:** A calibrated, honestly evaluated diabetes-risk screening model from the UCI Early Stage Diabetes dataset, exported to ONNX, running in the browser with parity guarantees, with doctor-approved bands and limitation text.
**Depends on:** Phase 5 merged.
**Exit criteria:** EDA + data card; model comparison with repeated CV; calibration + doctor-approved threshold/bands (ADR-0003); ONNX + TS runner with 100% band parity on fixtures; model card; published and in manifest.

## Start
```bash
git switch main && git pull --ff-only
git switch -c phase-06/ai-screening-model
```

---

### - [ ] Task 6.1 — Data acquisition, EDA, data card

**🤖 Prompt for Claude Code**
````text
Task 6.1 — UCI Early Stage Diabetes (id 529). Allowed deps (ml train group): ucimlrepo, matplotlib, xgboost, shap.
- `arogya-ml screening fetch` downloads via ucimlrepo (fallback: direct archive URL), saves ml/data/ucidiabetes/diabetes_data_upload.csv (it's 520 rows — commit it; record sha256 in MANIFEST.json; record license CC BY 4.0 + citation in README).
- Schema map to our slot ids (design §6.1 step 9 / content/workflows/diabetes_screening.json): Age→age (int), Gender→gender (Male=1/Female=0), Polyuria→polyuria … Obesity→obesity, class→label (Positive=1).
- EDA report ml/reports/diabetes_eda.md: class balance, per-feature prevalence by class, age distribution, duplicates (the dataset has many exact duplicate rows — quantify!), missingness, correlation, and a "Limitations" section: single hospital (Sylhet Diabetes Hospital), self-reported symptoms, likely case-control sampling (prevalence not representative → probabilities need careful wording), small n.
- Decide duplicate handling in the report: CV must use GROUPED folds by identical feature vector so duplicates never span train/test (prevents inflated scores). Implement group ids.
Tests: schema map, duplicate grouping.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
cd ml && uv run arogya-ml screening fetch && uv run arogya-ml screening eda && uv run pytest -k screening && cd ..
```
Read the Limitations section — you will need it in your thesis/report.

**🔀 Git**
```bash
git add -A
git commit -m "ml(screening): UCI diabetes dataset fetch, EDA and data card with duplicate-aware grouping"
git push -u origin phase-06/ai-screening-model
```

---

### - [ ] Task 6.2 — Model comparison (decision gate G4 part 1)

**🤖 Prompt for Claude Code**
````text
Task 6.2 — candidate comparison with grouped, stratified, repeated CV (5 folds × 5 repeats, StratifiedGroupKFold with shuffled seeds).
Candidates (sklearn Pipelines): LogisticRegression (L2, C grid), LogisticRegression (L1), RandomForest, XGBoost (small grid; max_depth ≤ 4), and a simple points-based baseline (count of positive cardinal symptoms) for reference.
Nested CV for hyperparameters (inner 3-fold) to avoid optimistic bias.
Metrics per candidate (mean ± sd): ROC-AUC, PR-AUC, sensitivity, specificity, PPV, NPV, F1 at default 0.5, Brier score, ECE (10 bins).
Report ml/reports/diabetes_model_comparison.md with table + ROC/PR/calibration plots (PNG in ml/reports/img/) and a recommendation weighing: performance, calibration, interpretability (explanations shown to patients), ONNX friendliness, robustness on duplicate-free folds.
Do not tune on all data. Seeded and reproducible.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
cd ml && uv run arogya-ml screening compare && cd ..
```
**Decide** the model (logistic regression is usually the best fit here: comparable AUC, interpretable factors, well-calibrated). Tell Claude Code your choice.

**🔀 Git**
```bash
git add -A
git commit -m "ml(screening): nested grouped CV comparison of screening model candidates"
git push
```

---

### - [ ] Task 6.3 — Calibration, threshold & risk bands (decision gate G4 part 2 — doctor)

**🧑 You do (doctor meeting, ~30 min)**
- Show the doctor the calibration plot and the sensitivity/specificity table at several thresholds. Ask them to choose:
  1. The threshold that moves someone into "moderate" and "high" bands (screening → favour **sensitivity ≥ 0.95**).
  2. Approve the patient wording in `result_low/moderate/high` and `result_limitations` (templates from Phase 4 — any change goes through the review UI again).
- Write their decisions in `content/workflows/_doctor_input.md` (bands section).

**🤖 Prompt for Claude Code**
````text
Task 6.3 — calibration and bands for the chosen model (<model from 6.2>).
- CalibratedClassifierCV (compare sigmoid vs isotonic via grouped CV Brier/ECE; isotonic may overfit at n=520 — justify choice).
- Threshold table at probabilities 0.1…0.9 (step 0.05): sensitivity, specificity, PPV, NPV, % flagged — from out-of-fold predictions.
- Bands config content/workflows/diabetes_bands.json: {model_version, cutoffs: {moderate: x, high: y}, rationale, approved_by_doctor_input_ref} using the doctor's choice from content/workflows/_doctor_input.md; validated by a small schema; goes through content review (it is medical content) — add item_type "bands" to the content module + schema + validator.
- Write docs/decisions/ADR-0003-screening-model.md (model, calibration, cutoffs, metrics at cutoffs, limitations).
- Report ml/reports/diabetes_calibration.md.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
cd ml && uv run arogya-ml screening calibrate && uv run arogya-ml content validate ../content && cd ..
```
Import + doctor approves `diabetes_bands` in the review UI (like Task 4.8), then export approvals.

**🔀 Git**
```bash
git add -A
git commit -m "ml(screening): calibration, doctor-approved risk bands and ADR-0003"
git push
```

---

### - [ ] Task 6.4 — Explanations, ONNX export, model card, publish

**🤖 Prompt for Claude Code**
````text
Task 6.4.
- Fit the final calibrated pipeline on all data.
- Explanations: for logistic regression, per-feature contribution = coef × (x − baseline) mapped to the slot ids; output top 3 positive contributors. (If a tree model was chosen: precompute exact TreeSHAP is not possible in browser → export a lookup-free linear surrogate and document the approximation.) Save explanation params into a JSON next to the model (screening_explain.json: {feature_order, coefs, baseline, calibration params}).
- ONNX: export via skl2onnx (calibrated pipeline) — output probability of class 1; if CalibratedClassifierCV export is unsupported for the chosen settings, export the base model + implement calibration (sigmoid A,B or isotonic thresholds) in the JSON and apply it in both Python and TS (document).
- Parity: Python pipeline vs ONNX on all 520 rows (|Δp| < 1e-5) AND band agreement 100%.
- Write content/fixtures/screening/parity.jsonl (100 rows: inputs by slot id → probability, band, top3).
- Model card ml/reports/model_card_screening_<version>.md (intended use: preliminary screening education; NOT diagnosis; population; metrics at cutoffs; limitations from 6.1; ethical considerations; how to report issues).
- `arogya-ml screening publish --version 1.0.0` → HF Hub models/screening/diabetes/1.0.0/{model.onnx, screening_explain.json, model_card.md}.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
cd ml && uv run arogya-ml screening export --version 1.0.0 && uv run pytest -k screening && uv run arogya-ml screening publish --version 1.0.0 && cd ..
cd backend && uv run arogyax models register --name diabetes_screening --version 1.0.0 --from-hf models/screening/diabetes/1.0.0 && cd ..
```

**🔀 Git**
```bash
git add -A
git commit -m "ml(screening): explanations, ONNX export with parity, model card, publish v1.0.0"
git push
```

---

### - [ ] Task 6.5 — TypeScript screening runner

**🤖 Prompt for Claude Code**
````text
Task 6.5 — frontend/src/ai/screening/.
- runner.ts: class ScreeningModel { static load({onnx: ArrayBuffer, explain: ExplainParams, bands: BandsConfig}); run(inputs: Record<SlotId, number>): Promise<ScreeningResult> }
  ScreeningResult = {probability, band: "low"|"moderate"|"high", topFactors: [{slotId, contribution}], modelVersion, bandsVersion}.
  Validates inputs: all 16 slots present, ranges (age 16–90, binaries 0/1) → throws ScreeningInputError (dialogue engine handles — never guess missing inputs).
- features.ts: slotsToInputs(slotValues) maps dialogue slot values (bool/int/enum) to the model's feature order from explain.feature_order.
- Test with content/fixtures/screening/parity.jsonl: probability |Δ| < 1e-4, band and top-3 order identical. Model files loaded like Task 5.9 (skip with message if absent; CI downloads by sha256).
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
cd frontend && pnpm vitest run src/ai/screening && cd ..
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(screening): browser ONNX screening runner with input validation and parity tests"
git push
```

---

## Finish Phase 6
```bash
git add docs/CHANGELOG.md && git commit -m "docs: changelog for phase 6" && git push
gh pr create --base main --head phase-06/ai-screening-model --title "Phase 6: Diabetes risk screening model" --web
gh pr checks --watch
gh pr merge --squash --delete-branch
git switch main && git pull --ff-only
git tag -a phase-06 -m "Phase 6 complete: screening v1.0.0" && git push origin phase-06
```
