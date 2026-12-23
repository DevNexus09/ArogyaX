# Doctor's non-negotiable danger signs

**Status: EMPTY. No doctor has given input yet.** The rules in `rules.json` are Claude's draft from public guidance (WHO IMCI, WHO dengue, NHS 999 criteria, FAST).

Ask the doctor:

1. Which danger signs must always send a patient to emergency care in Bangladesh?
2. Are any drafted rules too strict or too loose? Look at chest pain alone, any breathlessness, and fever with cold hands and feet.
3. Are the first-aid steps in the texts right? Look at chest compressions for an unconscious person, back blows for choking (including babies), and cooling a burn for 20 minutes before travelling.
4. Do you agree with the changes in the AI review below?

## Doctor's list

<!-- Write the answers here, with the date. -->

## AI review, 2026-12-23 (NOT a doctor, NOT an approval)

Claude reviewed its own draft at the owner's request. Every item still needs a real doctor.

**Gaps closed**
- Allergic reaction: hives or an insect sting with breathing trouble, wheezing or fainting now calls 999. Before, only face swelling did.
- Possible ectopic pregnancy: missed period with severe belly pain or fainting.
- Pregnancy: severe belly pain and repeated vomiting added.
- Dengue: heavy period, blood in stool and severe belly pain added.
- Head injury: fluid from the ear and blurred vision added as danger signs.
- Eye pain with blurred vision added to the eye rule.
- Newborn jaundice: yellow eyes or skin in a baby born today or yesterday is now an emergency (`RF_NEWBORN_JAUNDICE`). Before, it was "see a doctor today" at any age.
- Injuries: tetanus signs, deep wounds and serious burns (electric, chemical, large or face) are now emergencies, with two new messages. A stiff jaw alone is "see a doctor today".
- Throat, eye and bowel: cannot swallow at all, red eye with changed sight, red or sticky eyes in a newborn, and a possible blocked bowel now have rules (`RF_THROAT_DANGER`, `RF_EYE_EMERGENCY`, `RF_NEWBORN_EYE`, `RF_BOWEL_BLOCKAGE`).
- New rules: high blood pressure with danger signs, possible diabetic emergency, fainting, any head injury, jaundice, possible broken bone, blood in urine or fever with flank pain.

**False alarms reduced**
- Everyday phrases for a bad headache ("matha fete jacche") no longer mean "sudden severe headache" (999). They count as an ordinary headache.
- "bishom legeche", a fish bone in the throat, "jhimay" (dozing) and "mukh fule geche" (often a tooth problem) no longer trigger emergency rules.

**Texts corrected**
- Burn: cool the burn first, then go. The draft said the opposite.
- Choking: back blows added. Unconscious: chest compressions if not breathing.
- Fever danger signs: no longer suggests dengue is the only cause.

**Fever for 3 days** is now "urgent", to match its "see a doctor within 24 hours" action.

**Left as they were, on purpose:** chest pain alone, any breathlessness, and fever with cold hands and feet still send the patient to hospital. They will cause some unnecessary visits. Loosening them is the doctor's decision.

**Added with the last guidance topics, 2026-12-23:** `RF_SPINE_EMERGENCY`, `RF_DENTAL_DANGER`, `RF_HEAVY_PERIOD_DANGER`, `RF_JOINT_INFECTION` and `RF_EAR_DANGER`. `RF_PREGNANCY_BLEEDING` now also covers soaking a pad every hour. See questions 28 to 31 in `content/guidance/_doctor_input.md`.

## Full AI review, 2026-12-23 (NOT a doctor, NOT an approval)

Claude read all rules and emergency texts again at the owner's request. A real doctor still has to agree.

**Proposed answers to the four questions above**

1. *Signs that must always send a patient to emergency care:* the rules marked "emergency". The review found these missing, and they are now added: danger signs after birth, drowning, and electric shock without a burn.
2. *Too strict or too loose?* Keep chest pain, breathlessness, and fever with cold hands and feet as "hospital now". They cause extra visits, but missing them can kill.
3. *First aid:* chest compressions and 20 minutes of cooling are right. Back blows for a baby must be given with the baby lying face down, so that was added.
4. *Earlier AI changes:* agree.

**New rules**
- Hospital now: `RF_POSTPARTUM_DANGER`, `RF_ELECTRIC_SHOCK`, `RF_DROWNING`, `RF_JAUNDICE_DANGER`.
- Doctor within 24 hours: `RF_LEG_CLOT`, `RF_FOOT_ULCER`, `RF_CHILD_DIABETES`, `RF_INFECTED_WOUND`, `RF_FEVER_BELLY_PAIN`, `RF_EARLY_PREGNANCY_PAIN`.

**Rules extended**
- `RF_PREGNANCY_DANGER`: jaundice. `RF_HEAD_INJURY`: nosebleed. `RF_HEAT_STROKE`: fast breathing. `RF_DIABETES_DANGER`: breathlessness. `RF_EAR_DANGER`: swelling behind the ear.
- `RF_SEVERE_DEHYDRATION`: cold hands and feet, fainting, fast breathing.
- `RF_URINARY_DANGER`: burning urine with fever or in pregnancy.
- `RF_SPINE_EMERGENCY`: back pain with trouble holding urine and numbness or leg pain.

**New texts to check:** `emergency_electric_shock` and `emergency_drowning`.
