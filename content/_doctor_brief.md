# Brief for the reviewing doctor

**Written by Claude (AI), 2026-12-23. This is not a medical opinion and not an approval.** It shows where to look hardest. You decide every item, including those not mentioned here. AI has drafted a fix for most concerns. **Every fix is a draft that waits for your decision.** Unless noted, the drafts only make the app more careful, never less.

## What the app does with your approval

ArogyaX answers health questions in Bangla and English. Fixed safety rules check for danger signs first and show an emergency message. Only content you approve is shown to patients.

**How to answer:** open the item in the review screen. Choose **Approve**, or **Request changes** and write what should change. For questions with no item of their own, write your answer in this file.

**Suggested order:** Part A, then the 76 safety rules with their emergency messages, then guidance, then the rest.

## Part A. Most important concerns, with drafted fixes

For each one: is the draft right, too strict, or not strict enough? The rule names help you find the items in the review screen.

### A1. A parent asking about a child
**Problem:** the app planned to use the age in the **user's own profile**. If a parent aged 30 wrote about a baby with fever, a child with fast breathing, or a child who cannot drink, no emergency message appeared.
**Draft:** the app asks who has the problem and how old they are (`ask_who`, `ask_patient_age`). The chat is not built yet, so this is only in its plan.
**Question:** until the age is known, should these signs be treated as if the patient were a small child?
**Answer:**

### A2. Dengue danger signs after the fever has gone
**Problem:** danger signs often come when the fever goes down, but the dengue rules needed fever to be present now.
**Draft:** "had a fever in the last few days" now counts too. Dizziness **on standing**, or **severe** weakness, with fever means "hospital now" (`RF_DENGUE_WARNING`, `RF_DENGUE_SHOCK`). Ordinary dizziness or tiredness with fever does not.
**Answer:**

### A3. Heavy bleeding after birth showed wound advice
**Problem:** the first message said "press hard on the wound".
**Draft:** a new rule and message for bleeding after birth: call 999 or go to hospital, lie down, do not stay alone (`RF_POSTPARTUM_BLEEDING`, `emergency_birth_bleeding`). The general bleeding message now says to press only if the blood is from a wound.
**Question:** should the message say anything else, such as rubbing the womb or breastfeeding? No source was checked for this.
**Answer:**

### A4. Fainting in pregnancy
**Problem:** it gave only "within 24 hours".
**Draft:** hospital now (`RF_PREGNANCY_DANGER`).
**Answer:**

### A5. The most urgent first aid did not come first
**Problem:** emergency messages were sorted by name. An unconscious person with chest pain got "sit down and rest" first.
**Draft order:**
1. Electric shock (turn off the power) and drowning (rescue breaths)
2. Unconscious
3. Choking
4. Severe allergy and severe breathing trouble
5. Bleeding after birth or in pregnancy
6. Other heavy bleeding
7. Seizure
8. All other emergencies

**Answer:**

### A6. Severe allergy without face swelling
**Problem:** hives with vomiting or trouble swallowing, or a sting with dizziness, gave nothing. The message did not say to lie down.
**Draft:** all of these now call 999, and the message says to lie down, or sit up if breathing is hard (`RF_ANAPHYLAXIS`). Some viral illnesses cause hives and vomiting, so expect false alarms.
**Answer:**

### A7. Low blood sugar had no rule
**Draft:** a person who takes diabetes medicine and is shaky, sweaty or dizzy is told to take something sweet if fully awake, repeat after 10 to 15 minutes, and get help if it does not work (`RF_LOW_SUGAR`, `emergency_low_sugar`).
**Answer:**

## Part B. Where guidance and rules disagreed

| Situation | Draft | Your decision |
|---|---|---|
| Fever and light hurts the eyes | Call 999 (`RF_MENINGITIS`) | |
| Headache with blurred vision. Migraine can cause this too | Hospital now (`RF_HEADACHE_VISION`) | |
| Very strong side or kidney pain | Hospital now (`RF_SEVERE_FLANK_PAIN`) | |
| Very bad eye pain | Hospital now (`RF_EYE_EMERGENCY`) | |
| Sudden numbness on one side | Counts as a stroke sign | |
| Fever with a rash | Within 24 hours (`RF_FEVER_RASH`) | |
| Coughing up **a lot of** blood | Hospital now (`RF_COUGHING_BLOOD_HEAVY`) | |

**Not changed. You need to decide:**

| Situation | The disagreement | Your decision |
|---|---|---|
| Coughing up **a little** blood | Pneumonia, and cold and flu, say "now". Cough, TB and the rule say "same day" | |
| Sudden loss of balance | Our stroke text says "now", but there is no rule. People also say this for ordinary dizziness | |
| Back pain and "cannot hold urine" (প্রস্রাব ধরে রাখতে পারি না) | Our back pain text says "now", but the rule treats the phrase as a urine-infection sign | |

## Part C. Check these messages and texts

**Drafted:**
1. **Choking.** Adds abdominal thrusts, chest thrusts for a baby under 1, and CPR. It says no abdominal thrusts in pregnancy. *Is it too long to follow in an emergency? What should a pregnant woman get instead?*
2. **Poison.** Pesticide on the skin or breathed in now counts. The message says to take off those clothes and wash the skin. The source is a university page, not WHO.
3. **Tuberculosis, English.** Now "weakness or loss of movement in part of the body", so it is not read as ordinary weakness.

**Not changed. You need to decide:**
4. **Poison taken on purpose.** The poison message comes first and the support message second. *Is that order right?*
5. **Leg clot in pregnancy or after birth.** A painful, swollen leg gives "within 24 hours". *Should it be "hospital now" for these women?*
6. **Fever medicine.** No text names paracetamol. *May we name it, with no dose?*
7. **Helplines.** Please confirm Kaan Pete Roi (09612-119911, 3 PM to 3 AM). The government line 16263 is not mentioned. News reports say it was suspended and came back in December 2026. *Add it only if you can confirm that it is running?*

## Part D. Diabetes screening

1. **"The risk looks low" may falsely reassure.** People are only offered this check when they already have 2 classic signs. *Should every result, even low, recommend a blood sugar test?*
2. **People who already have diabetes, or are pregnant, are not asked about it.** *Should they skip the check?*
3. **"About X out of 100 people had diabetes"** comes from 520 people at one diabetes hospital, not from the general public. The real chance may be lower. *Is this sentence acceptable?*
4. **Two questions still need your answer:** when to offer it (now any 2 of 4 signs), and the BMI limit for obesity (now 27.5). See `workflows/_doctor_input.md`.

## Part E. What only you can tell us

1. Your own list of danger signs that must always go to emergency care. This is **still empty** in `safety/_doctor_input.md`.
2. Is "call 999 or go to the nearest hospital" realistic in rural areas? For snake bites, should we say which hospitals keep antivenom?
3. The national dengue guideline may have been updated in 2026. If you have it, please share it.
4. Newborns: very cold body, very little movement, or a red or leaking cord have no rule. Should they?
5. Which missing topics matter most? Suggested: pregnancy and after birth, newborn care, malaria (Hill Tracts), chikungunya, measles.
6. Is the Bangla natural, and right for patients who read little?

The 34 earlier questions, each with an AI suggestion, are in `guidance/_doctor_input.md`. Please check numbers 3, 7, 10 and 33 first.

## What was and was not checked

- **Read in full by AI:** all rules, every patient message in Bangla and English, all 37 English topics, and the "Danger signs" section of all 37 Bangla topics.
- **Tested:** every drafted rule change has test cases, and both copies of the rule checker give the same results.
- **Not checked:** the other Bangla sections line by line, the older Banglish messages, the consent texts, every symptom phrase, and every source again. No Bangla speaker has read the new Bangla and Banglish texts.
- The chat is not built yet. Results show what the rules return, not a real conversation.

**Outside sources for this brief:** [NHS on choking children](https://www.nhs.uk/baby/first-aid-and-safety/first-aid/how-to-stop-a-child-from-choking/), [NEAS on choking](https://www.neas.nhs.uk/community-learning/emergency-advice/choking), [WHO on dengue](https://www.who.int/news-room/q-a-detail/dengue-and-severe-dengue), [CDC on dengue signs](https://www.cdc.gov/dengue/hcp/clinical-signs), [NHS on clots in pregnancy](https://www.nhs.uk/pregnancy/complications/deep-vein-thrombosis), [Penn State on pesticide first aid](https://extension.psu.edu/first-aid-for-pesticide-poisoning), [bdnews24 on 16263](https://bdnews24.com/health/imgu0p6zxc). These were read as search summaries, not full pages.
