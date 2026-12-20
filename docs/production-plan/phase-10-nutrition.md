# Phase 10 — Nutrition Planner (FR-04)

**Branch:** `phase-10/nutrition`
**Goal:** Personalised, budget-conscious daily/weekly Bangladeshi meal plans computed **offline** in the browser from a curated food composition + price dataset, with honest infeasibility explanations.
**Depends on:** Phase 3 merged (sync). Independent of Phases 4–9 except the shared content-review flow.
**Exit criteria:** ≈150 foods with nutrients and Dhaka prices imported and reviewed; requirement calculator and rules approved; optimizer (ADR-0008) runs offline < 2 s for a weekly plan; infeasible inputs explained; plans saved & synced; property tests prove constraint satisfaction and budget adherence.

> Scope guard (proposal): general planning support only — **no disease-specific therapeutic diets**. Users' "known conditions" are not used to prescribe diets; at most they show "ask your doctor about diet for your condition".

## Start
```bash
git switch main && git pull --ff-only
git switch -c phase-10/nutrition
```

---

### - [ ] Task 10.1 — Food composition & price data (manual-heavy)

**🧑 You do first (manual, ~2–3 days)**
1. Get the **Food Composition Table for Bangladesh** (INFS Dhaka University / FAO, 2013) PDF.
2. Choose ≈150 commonly eaten foods (rice varieties, atta/ruti, lentils (masoor, mung, chola), eggs, common fish (rui, pangas, tilapia, ilish, small fish like mola), chicken, beef, milk, common vegetables & leafy greens (lal shak, pui shak, data shak), potatoes, fruits (banana, guava, mango, papaya), oil, sugar, puffed rice/chira, etc.).
3. Claude Code will create a CSV template and try to extract tables from the PDF; **you check every extracted row** against the PDF (numbers matter).
4. Prices: collect current **Dhaka retail prices** for those foods from **TCB daily market price lists** (tcb.gov.bd) and/or your own market visit; record `source` and `observed_on` for each. Unit = price per kg (or per piece for eggs → convert with average weight, note it).
5. Ask your doctor (or a nutritionist if available) to review the nutrient rules in Task 10.2.

**🤖 Prompt for Claude Code**
````text
Task 10.1 — nutrition data. Allowed deps (ml): pdfplumber.
- ml/data/nutrition/foods_template.csv columns: code, name_en, name_bn, banglish_aliases (|-separated), food_group (cereal, pulse, vegetable, leafy_veg, fruit, fish, meat, egg, milk, oil, sugar, other), edible_portion (0–1), per100g: energy_kcal, protein_g, fat_g, carb_g, fibre_g, calcium_mg, iron_mg, vitamin_a_rae_ug, vitamin_c_mg, (others only if present for all), is_vegetarian, common_allergens (|-separated: fish, egg, milk, nuts, gluten, shellfish), typical_portion_g, max_portion_g, meal_slots (breakfast|lunch|dinner|snack), source_ref (FCT table/page).
- `arogya-ml nutrition extract-fct --pdf <path> --codes <list>` best-effort table extraction into the template with a `needs_check=true` column for every row; owner verifies.
- ml/data/nutrition/prices.csv: food_code, price_paisa_per_kg, unit_note, source, observed_on (ISO date), market (Dhaka).
- Validator `arogya-ml nutrition validate`: ranges (energy 0–900 kcal/100g, macros sum ≤ 100 g), required fields, every food has a price row ≤ 90 days old (warn) / missing (error unless flagged `price_optional`), aliases unique.
- Backend: nutrition module tables foods, food_prices (design §5); `arogyax nutrition import --foods … --prices …` (upsert by code; prices append history); GET /api/v1/nutrition/catalog?since= (foods + latest prices, cacheable) ; admin endpoints for price CSV upload with validation report (reused pattern later in Phase 13).
- Offline: catalog cached in Dexie table foods (version from server); refreshed when online (price "updated on" displayed).
Tests: validator, import upsert & price history, catalog endpoint.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
cd ml && uv run arogya-ml nutrition validate && cd ..
cd backend && uv run arogyax nutrition import --foods ../ml/data/nutrition/foods.csv --prices ../ml/data/nutrition/prices.csv && cd ..
make be-test
```

**🔀 Git**
```bash
git add -A
git commit -m "data(nutrition): Bangladesh food composition subset, Dhaka prices, import and catalog API"
git push -u origin phase-10/nutrition
```

---

### - [ ] Task 10.2 — Requirement calculator & nutrition rules (reviewed content)

**🤖 Prompt for Claude Code**
````text
Task 10.2 — frontend/src/features/nutrition/engine/requirements.ts (pure TS) + rules as content.
- content/nutrition/rules.json (new content item_type "nutrition_rules" → schema + validator + review like Phase 4): activity factors (sedentary 1.2, light 1.375, moderate 1.55, active 1.725), energy formula Mifflin-St Jeor, macro ranges (protein 10–15% energy or ≥0.8 g/kg, fat 15–30%, carbs 55–75% per WHO/FAO), fibre target, micronutrient targets by age/sex for iron, calcium, vitamin A, vitamin C (cite WHO/FAO RNI sources), minimum meal structure (Bangladeshi pattern: breakfast, lunch, dinner, optional snack; rice or ruti at main meals unless user excludes), variety rules (same main protein ≤ 2 days in a row; ≥ 3 vegetable types per day), age limits (adults 18–64 only in v1; others get a "please consult a doctor/nutritionist" message), pregnancy → excluded (out of scope) with message.
- computeTargets(profile: {age, sex, heightCm, weightKg, activity}, rules) -> Targets {energyKcal: {min,max}, proteinG: {min}, fatG: {min,max}, carbG: {min,max}, fibreG: {min}, micros: {...}}; returns ineligible reasons when out of scope.
- Tests with worked examples (hand-computed in the test comments).
Doctor reviews nutrition_rules in the review UI.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
cd frontend && pnpm vitest run src/features/nutrition/engine && cd ..
cd ml && uv run arogya-ml content validate ../content && cd ..
```
Doctor/nutritionist approves `nutrition_rules` (import → review → export approvals).

**🔀 Git**
```bash
git add -A
git commit -m "feat(nutrition): requirement calculator and doctor-reviewed nutrition rules"
git push
```

---

### - [ ] Task 10.3 — Meal optimizer + infeasibility explainer (decision gate G9)

**🤖 Prompt for Claude Code**
````text
Task 10.3 — optimizer (frontend/src/features/nutrition/engine/). Read design C10.
Step A (spike, ~1 h of your time): compare glpk.js (WASM, MILP) vs javascript-lp-solver on a fixture weekly problem: correctness, solve time on desktop + mid-range phone (via a dev route), bundle size. Write docs/decisions/ADR-0008-lp-solver.md with the numbers and STOP for my decision before Step B.
Step B (after decision):
- planDay(inputs) and planWeek(inputs) where inputs = {targets, budgetPaisaPerDay, foods (filtered), preferences: {vegetarian, excludeFoods[], allergies[], likedFoods[] (soft), availableFoods[] (optional hard filter)}, rules}.
- Model: decision vars = grams of food f in meal slot m (continuous, 0..max_portion; with binary "used" vars to enforce min portion when used, and max distinct foods per meal ≤ 4). Constraints: energy/macros within range, micros ≥ targets (soft with penalty if needed), cost ≤ budget (hard), meal structure, allergies/excludes (hard filter before model), variety across days (week mode: penalise repeating main protein). Objective: minimise cost + λ·deviation − μ·preference score.
- Rule-based pre-filter then solve; time limit 2 s; deterministic tie-breaking.
- Infeasibility explainer: if infeasible, relaxation ladder: (1) drop soft prefs, (2) relax micronutrients to 80%, (3) relax variety, (4) report the minimum budget needed for targets (solve min-cost without budget) and which constraint blocks (budget vs allergy-excluded groups vs availability). Return {status: "ok"|"relaxed"|"infeasible", relaxations[], explanation codes} — UI turns codes into bn/en messages. NEVER present a relaxed plan as fully meeting targets.
- Substitutions: for each item, up to 3 same-group alternatives within ±15% cost and similar macros.
- Run in a Web Worker.
Tests: property tests (fast-check) over random profiles/budgets/preferences: every "ok" plan satisfies all hard constraints and budget; allergens never appear; infeasible cases return an explanation; weekly variety constraint holds.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
- Read ADR-0008 numbers → decide → reply "Use <library>, proceed with Step B".
```bash
cd frontend && pnpm vitest run src/features/nutrition && cd ..
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(nutrition): offline MILP meal optimizer with substitutions and infeasibility explainer"
git push
```

---

### - [ ] Task 10.4 — Nutrition UI, saved plans, sync

**🤖 Prompt for Claude Code**
````text
Task 10.4 — /nutrition feature.
- Setup wizard: profile values prefilled from patient profile (editable here without changing profile unless user chooses), activity level, daily budget (BDT), vegetarian, allergies (multi-select), foods to avoid, foods I like, "only foods I have at home" (optional pick list).
- Plan view: day / week toggle; per meal cards (food, grams + household measure (cup/piece/handful mapping from typical_portion_g), cost); daily totals vs targets (bars with numbers, not colour-only); cost summary; price freshness ("prices from TCB, 12 Dec 2026"; offline: "prices may be outdated — last updated N days ago" when > 14 days); substitution sheet per item; "Regenerate"; relaxed/infeasible banners with explanation.
- Save plan → meal_plans (PATIENT_EDITABLE, synced, encrypted fields: inputs) ; list of saved plans; shopping list (aggregate week grams → kg + estimated cost).
- Disclaimer: general guidance, not a therapeutic diet; if profile known_conditions non-empty → "ask your doctor about diet for your condition".
- Assistant route target "nutrition" (from Phase 7) deep-links here.
Component tests + Playwright: offline plan generation after catalog cached.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make check
make dev   # create plans with tight budgets (e.g., 80 BDT/day) to see the infeasibility explanation
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(nutrition): planner UI, saved plans with sync, shopping list and price freshness"
git push
```

---

### - [ ] Task 10.5 — Nutrition evaluation

**🤖 Prompt for Claude Code**
````text
Task 10.5 — `pnpm nutrition:eval` script (Node, runs the engine headless) over 500 generated personas (age 18–64, both sexes, activity levels, budgets 60–400 BDT/day, random allergies/vegetarian): metrics = % ok / relaxed / infeasible, constraint satisfaction rate per nutrient, budget adherence (must be 100% for ok/relaxed), mean cost vs budget, solve time p50/p95, variety score. Output docs/evaluation/nutrition_eval.md. Add 10 hand-checked personas as fixtures with expected status.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
cd frontend && pnpm nutrition:eval && cd ..
```

**🔀 Git**
```bash
git add -A
git commit -m "test(nutrition): persona-based evaluation of constraint satisfaction and budget adherence"
git push
```

---

## Finish Phase 10
```bash
git add docs/CHANGELOG.md && git commit -m "docs: changelog for phase 10" && git push
gh pr create --base main --head phase-10/nutrition --title "Phase 10: Nutrition planner" --web
gh pr checks --watch
gh pr merge --squash --delete-branch
git switch main && git pull --ff-only
git tag -a phase-10 -m "Phase 10 complete: nutrition" && git push origin phase-10
```
