# Doctor's input on the guidance topics

**Status: EMPTY. No doctor has reviewed any topic yet.** The drafts come from the sources in `_sources.yaml`, plus our own safety rules.

Below, each question has a **proposed answer from Claude (AI, not a doctor)**, and the drafts already follow it. The doctor only needs to say "agree" or correct it.

1. **Is this unsourced line right?** One is left (search for "reviewer to confirm"): go for the rabies vaccine even if the animal looks healthy. *Proposed: yes. Rabies is fatal, and a person cannot judge the animal safely.*
2. **Fever: see a doctor the same day from day 3?** NHS says 5 days for children. *Proposed: keep 3. Dengue danger signs often come as the fever falls.*
3. **Any fever, or any high blood pressure, in pregnancy is an emergency. Too strict?** *Proposed: keep it. The app cannot examine the patient. If it sends too many people, change fever without other signs to "same day".*
4. **Avoid ibuprofen and aspirin for any fever until a doctor says otherwise?** *Proposed: yes. WHO, NHS and DGHS say to avoid them in dengue, and patients cannot tell early dengue apart.*
5. **180/120 or more with no symptoms: measure again, then see a doctor the same day?** *Proposed: yes. The American Heart Association says to measure again and contact a professional as soon as possible.*
6. **Heart attack with few or no signs in older people and people with diabetes?** *Added, from NHLBI.*
7. **Aspirin for a suspected heart attack?** *Added without a dose: ask 999 or a doctor by phone, and never with an allergy. NHS says to take it. Our rule forbids doses.*
8. **Tepid sponging in dengue?** DGHS 2018 advises it; NHS advises against it for children. *Proposed: keep it out. Rest, fluids and danger signs matter more.*
9. **Is the 2018 DGHS dengue guideline still current?** *Not settled. News from June 2026 says the national guideline was updated, but the new text was not found. Please share it if you have it.*
10. **Cough: see a doctor from 2 weeks?** NHS says 3. *Proposed: keep 2. TB is common here, and the DGHS desk guide uses 2 weeks for people with diabetes.*
11. **Jaundice in pregnancy: go to hospital now?** *Proposed: keep it. WHO says up to 20 to 25% of women who get hepatitis E in the last three months may die.*
12. **Confusion or unusual sleepiness with jaundice as an emergency?** *Proposed: yes. NHS lists confusion as a sign of serious liver disease.*
13. **Yellow eyes or dark urine while on TB medicine: same day?** *Proposed: yes. MedlinePlus says to call the doctor immediately. Also added: TB tests and treatment are free (National TB Control Programme).*
14. **Snake bite: name drooping eyelids, and say a krait bite can be painless?** *Added, from the WHO South-East Asia guideline.*
15. **Squeeze an animal bite?** NHS says gently; WHO only says wash for 15 minutes. *Proposed: keep it out. Washing is what matters, and squeezing may delay it.*
16. **Jaundice in the first 24 hours of life is an emergency (NHS). Is `RF_NEWBORN_JAUNDICE` right?** The app knows only the birth date, so it fires for a baby born today or yesterday. Older babies with jaundice get "see a doctor today". *Proposed: yes. Added at the owner's request.*

17. **Every seizure is an emergency in our rules, even with known epilepsy.** NHS says people with known epilepsy do not always need an ambulance. *Proposed: keep it. The text also tells them to follow their doctor's plan.*
18. **Folk cures for a seizure, such as smelling a shoe or onion, are not named, because no source mentions them.** *Proposed: name them as "do not do this" if the doctor agrees.*
19. **Burning urine with very little urine is an emergency (possible sepsis). Too strict?** *Proposed: keep it. Drinking too little can also cause it, so expect some false alarms.*
20. **Very strong kidney stone pain: go to hospital now?** NHS says urgent, not emergency. *Proposed: keep it, to match our rule for severe belly pain.*
21. **Are the four new rules right?** `RF_TETANUS` (stiff jaw with a wound or another tetanus sign), `RF_DEEP_WOUND` and `RF_SERIOUS_BURN` (electric, chemical, large or face burn) are emergencies. `RF_JAW_STIFFNESS` (stiff jaw alone) means "see a doctor today", because it is often a tooth problem, but WHO says a tetanus wound may be forgotten. *Proposed: yes. Added at the owner's request.*

22. **Painkillers for headache on no more than 2 days a week (NHS, for migraine).** *Proposed: keep it. It is a limit on how often, not a dose.*
23. **Blood in the stool: see a doctor the same day, even if it looks like piles.** NHS allows longer. *Proposed: keep it, to match `RF_BLOOD_IN_STOOL`.*
24. **No stool or gas with a swollen belly or repeated vomiting: hospital now?** MedlinePlus says contact a doctor. *Proposed: yes, it may be a blocked bowel.*
25. **Ringworm: no steroid or mixed steroid cream unless a doctor says so (CDC).** *Proposed: yes.* The CDC page refused our tool, so this was read from a search result. Please check it.
26. **Helpline: Kaan Pete Roi 09612-119911, 3 PM to 3 AM.** The number is on their contact page; the hours were not. *Please call to confirm before release.*
27. **Are these rules right?** `RF_THROAT_DANGER` (cannot swallow at all, or sore throat with a mouth that will not open) is an emergency. `RF_BOWEL_BLOCKAGE` (no stool or gas, with a swollen belly or vomiting) and a red eye with changed sight, light hurting it or a severe headache mean "hospital now". `RF_NEWBORN_EYE` (red or sticky eyes under 1 month) means "see a doctor today". People may say "gilte pari na" when it only hurts to swallow, so expect some false alarms. *Proposed: yes. Added at the owner's request.*
28. **Is `RF_SPINE_EMERGENCY` right?** Hospital now for numbness around the genitals or anus, both legs weak, or back pain with weakness or loss of urine or stool control. "Cannot hold urine" (prosrab dhore rakhte pari na) stays a urine-infection sign, so with back pain it raises no alert. *Proposed: yes (NHS). Please say if back pain with that phrase should also go to hospital.*
29. **Is `RF_DENTAL_DANGER` right?** Toothache with a mouth that will not open means hospital now (NHS). *Proposed: yes.*
30. **Is `RF_HEAVY_PERIOD_DANGER` right?** Soaking a pad every hour, or a heavy period with fainting, dizziness or severe weakness, means hospital now. In pregnancy, soaking pads is an emergency. MedlinePlus only says contact a doctor. *Proposed: yes. A patient at home cannot measure blood loss.*
31. **Are `RF_JOINT_INFECTION` and `RF_EAR_DANGER` right?** Joint pain or swelling with fever, pus from the ear, or sudden hearing loss mean "see a doctor today". *Proposed: yes (NHS). Many viral fevers bring joint pain, and many people have had a running ear for months, so expect some extra visits.*
32. **Common home habits not named, because our sources do not mention them:** hot oil in the ear, and hormone pills taken without advice to stop or bring on a period. *Proposed: name both as "do not do this" if the doctor agrees.*

## Doctor's answers

<!-- Write the answers here, with the date. -->

## AI review of batch 1, 2026-12-23 (NOT a doctor, NOT an approval)

Claude reviewed its own drafts at the owner's request. Every topic still needs a real doctor.

- **Pregnancy (hypertension, fever, dengue):** now an emergency, to match `RF_PREGNANCY_DANGER`. The dengue draft had only said "go sooner".
- **Diabetes:** a child with symptoms goes the same day; get help if low sugar does not improve.
- **Hypertension:** do not stop medicine because you feel well; what to do about a very high reading without symptoms.
- **Heart attack:** call for help first; do not mistake it for "gas" and wait.
- **Stroke:** nothing by mouth; the hospital needs to do a brain scan quickly.
- **Asthma:** confusion or sleepiness added as a danger sign.
- **Fever and dengue:** no ibuprofen or aspirin for any fever unless a doctor says so; no antibiotics (or, in dengue, steroids) on your own.
- **Diarrhoea:** sunken eyes, little urine and no tears are now called danger signs where they are first listed; malnourished children added as high risk; do not make ORS stronger or weaker; vomiting that stops ORS staying down means same-day care.

## AI review of batch 2, 2026-12-23 (NOT a doctor, NOT an approval)

Done while drafting, against the sources and `rules.json`. Every topic still needs a real doctor.

- **Pregnancy:** fever is an emergency in typhoid, pneumonia, cold and flu, and food poisoning; so is jaundice. Flu symptoms without fever mean same-day care.
- **Pneumonia, cough, cold and flu:** fever with very fast breathing means hospital now, to match `RF_SEPSIS`.
- **Cold and flu:** warns that dengue can start the same way.
- **Food poisoning:** much less urine is an emergency, to match `RF_SEVERE_DEHYDRATION`. NHS only says ask a pharmacist.
- **Tuberculosis:** yellow eyes or skin while on TB medicine means same-day care.
- **Jaundice:** no medicine, even for fever, without asking a doctor; warns about herbal cures.
- **Bites:** matches our emergency texts (no cutting, sucking or tight tying; 15 minutes of washing).

## Open items closed, 2026-12-23 (AI work, NOT an approval)

Lines marked "reviewer to confirm" now have a named source, were reworded to match one, or were removed; one is left (question 1). Some sources are outside WHO, DGHS, NHS and CDC, because those did not cover the point: NHLBI and MedlinePlus (US National Institutes of Health), American Heart Association, St John Ambulance, Government of Canada, and the Bangladesh National TB Control Programme.

- **Newborn jaundice:** the draft said "same day" at any age. In the first 24 hours it is now an emergency.
- **Snake bite:** a krait bite may be painless and leave no mark; drooping eyelids added.
- **ORS:** throw away what is left after 12 hours.
- **Removed:** "several people who ate the same food", turmeric and oil on bites (WHO names chilli, plant juices, acids and alkalis), and "do not make ORS stronger or weaker".

## AI review of batch 3, 2026-12-23 (NOT a doctor, NOT an approval)

Seizures, burns, wounds and bleeding, heat illness, anaemia, urinary infection, kidney stones, gastritis. Every line names a source or a safety rule. MedlinePlus (US National Institutes of Health) and St John Ambulance are used where WHO and NHS did not cover the point.

- **Fixed, wounds:** a deep wound, something stuck in it, or lost feeling was "same day". NHS says hospital now.
- **Fixed, heat illness:** fainting in the heat was "same day" in one section and an emergency in another. It is now an emergency.
- **Added, heat stroke:** do not give fever medicine.
- **Checked, gastritis:** the text says a heart attack can feel like gastric pain (NHS).

## AI review of batch 4, 2026-12-23 (NOT a doctor, NOT an approval)

Headache and migraine, allergy and itching, stress, anxiety and low mood, constipation and piles, ringworm, scabies, eye problems, sore throat. Every line names a source or a safety rule.

- **Fixed, headache:** blurred or double vision is now an emergency (NHS). A migraine over 3 days, flashing lights over 1 hour, or migraine in pregnancy is "same day".
- **Fixed, piles:** very bad pain is now "hospital now" (NHS).
- **Added, eyes:** a yearly eye check in diabetes (DGHS desk guide).
- **Checked, low mood:** the helpline and 999 come first in the danger signs, and chest pain is never put down to worry.

## AI review of batch 5, 2026-12-23 (NOT a doctor, NOT an approval)

Ear problems, tooth and gum problems, back and neck pain, joint and muscle pain, period problems. All 37 topics now have a draft. Every line names a source or a safety rule.

- **Sources added:** NHS pages on hearing loss, mastoiditis, dental abscess, mouth cancer, septic arthritis, gout, postmenopausal bleeding and ectopic pregnancy; MedlinePlus on vaginal bleeding; WHO on dengue.
- **Fixed, periods:** breathlessness was listed as an ordinary sign of heavy periods and also as a danger sign. It is now only a danger sign.
- **Added, periods:** lower belly pain when pregnancy is possible means same-day care.
- **Added, joint pain:** no ibuprofen or aspirin with fever unless a doctor says so, because of dengue.
- **Added, teeth:** jaw pain with chest pain may be a heart attack; bleeding gums with fever may be dengue.

## Full AI review of all 37 topics, 2026-12-23 (NOT a doctor, NOT an approval)

Every "When to see a doctor" and "Danger signs" section was compared with the safety rules and with the other topics.

- **Fixed, chest pain and breathlessness:** cough, cold and flu, pneumonia, asthma, anaemia and heart attack said "same day", but the app's alert says "hospital now". The text now says "hospital now" too.
- **Fixed, a child whose chest pulls in:** cough and asthma said "doctor straight away". They now say "hospital now".
- **Fixed, food poisoning:** severe belly pain was "same day" in one section and an emergency in the next. It is now an emergency.
- **Fixed, nosebleed with fever:** "hospital the same day" is now "hospital now".
- **Added, burns:** any electric shock means hospital now, even without a burn.
- **Added, diabetes:** a new cut or sore on the foot means same-day care.

Extra questions for the doctor:

33. **Is chest pain or any new breathlessness always "hospital now"?** NHS lets some milder cases see a doctor first. *Proposed: keep it. The app cannot examine the patient, and a missed heart attack is worse than an unneeded visit.*
34. **Are the rules for the first 6 weeks after birth right?** There is no guidance topic on this yet. *Proposed: yes, and add a topic on pregnancy and after birth.*
