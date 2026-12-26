# NLP model benchmark — 2026-12-25

> **The test set is not hand-written** (source: llm). Use these scores to compare the candidates, not as the accuracy on real patients. They are likely too high.

- test: test_v1.jsonl, 313 rows
- sources: ['llm']
- training rows: 9507 (10% of them for validation)
- seeds: 3
- settings: {'lr': 5e-05, 'epochs': 20, 'patience': 2, 'batch': 32, 'max_len': 128, 'warmup': 0.1, 'tag_weight': 1.0, 'fp16': True}
- device: cuda

Scores are the mean ± standard deviation over the seeds.

## Test scores

| Model | Intent acc | Intent macro-F1 | Entity F1 | Pipeline symptom F1 | … with negation |
| --- | --- | --- | --- | --- | --- |
| minilm | 0.823 ± 0.014 | 0.783 ± 0.022 | 0.471 ± 0.018 | 0.568 ± 0.007 | 0.533 ± 0.004 |
| distilmbert | 0.807 ± 0.010 | 0.767 ± 0.015 | 0.443 ± 0.006 | 0.556 ± 0.005 | 0.516 ± 0.001 |
| xlmr-base | 0.856 ± 0.007 | 0.819 ± 0.015 | 0.530 ± 0.012 | 0.582 ± 0.008 | 0.554 ± 0.007 |
| mmbert-small | 0.840 ± 0.005 | 0.801 ± 0.008 | 0.513 ± 0.012 | 0.568 ± 0.008 | 0.542 ± 0.009 |
| lexicon only (5.6) | n/a | n/a | n/a | 0.645 | 0.623 |

## Val scores

| Model | Intent acc | Intent macro-F1 | Entity F1 |
| --- | --- | --- | --- |
| minilm | 0.930 ± 0.004 | 0.936 ± 0.007 | 0.894 ± 0.006 |
| distilmbert | 0.932 ± 0.006 | 0.936 ± 0.009 | 0.899 ± 0.003 |
| xlmr-base | 0.950 ± 0.005 | 0.958 ± 0.008 | 0.932 ± 0.004 |
| mmbert-small | 0.942 ± 0.008 | 0.950 ± 0.011 | 0.915 ± 0.006 |

## Size and speed

One message of 64 tokens on one CPU thread. This is not the speed on a phone: the 300 ms target has to be measured there.

| Model | Params (M) | fp32 MB | int8 MB | ≤ 130 MB | p50 ms | p95 ms |
| --- | --- | --- | --- | --- | --- | --- |
| minilm | 117.7 | 470 | 118 | yes | 26.5 | 36.9 |
| distilmbert | 134.8 | 539 | 135 | no | 42.5 | 56.4 |
| xlmr-base | 278.1 | 1110 | 278 | no | 86.3 | 120.7 |
| mmbert-small | 140.5 | 563 | 142 | no | 53.3 | 75.5 |

## Test scores per language

| Model | Language | Intent acc | Intent macro-F1 | Entity F1 | Pipeline symptom F1 | … with negation |
| --- | --- | --- | --- | --- | --- | --- |
| minilm | banglish | 0.752 | 0.696 | 0.385 | 0.604 | 0.550 |
| minilm | bn | 0.857 | 0.825 | 0.505 | 0.646 | 0.607 |
| minilm | en | 0.831 | 0.787 | 0.461 | 0.474 | 0.439 |
| minilm | mixed | 0.853 | 0.812 | 0.526 | 0.546 | 0.532 |
| distilmbert | banglish | 0.786 | 0.768 | 0.360 | 0.602 | 0.560 |
| distilmbert | bn | 0.823 | 0.776 | 0.481 | 0.633 | 0.568 |
| distilmbert | en | 0.797 | 0.727 | 0.429 | 0.469 | 0.432 |
| distilmbert | mixed | 0.823 | 0.778 | 0.498 | 0.512 | 0.499 |
| xlmr-base | banglish | 0.833 | 0.799 | 0.442 | 0.630 | 0.608 |
| xlmr-base | bn | 0.878 | 0.850 | 0.544 | 0.659 | 0.614 |
| xlmr-base | en | 0.865 | 0.822 | 0.534 | 0.484 | 0.452 |
| xlmr-base | mixed | 0.848 | 0.801 | 0.593 | 0.551 | 0.541 |
| mmbert-small | banglish | 0.803 | 0.758 | 0.446 | 0.599 | 0.581 |
| mmbert-small | bn | 0.835 | 0.786 | 0.498 | 0.634 | 0.585 |
| mmbert-small | en | 0.882 | 0.850 | 0.548 | 0.488 | 0.464 |
| mmbert-small | mixed | 0.840 | 0.790 | 0.559 | 0.543 | 0.533 |
| lexicon only (5.6) | banglish | n/a | n/a | n/a | 0.702 | 0.667 |
| lexicon only (5.6) | bn | n/a | n/a | n/a | 0.698 | 0.667 |
| lexicon only (5.6) | en | n/a | n/a | n/a | 0.537 | 0.519 |
| lexicon only (5.6) | mixed | n/a | n/a | n/a | 0.632 | 0.632 |

## Recommendation

**minilm** has the best test intent macro-F1 (0.783 ± 0.022) of the candidates whose int8 file is at most 130 MB (118 MB). Its weakest language is banglish (0.696). xlmr-base scores higher (0.819 ± 0.015) but is 278 MB. mmbert-small scores higher (0.801 ± 0.008) but is 142 MB.

The owner decides (gate G3) and records it in ADR-0002.

## minilm: confusion matrix (seed 0, rows are the true intent)

|  | answer_no | answer_value | answer_yes | ask_health_info | book_doctor | cost_help | emergency | goodbye | greeting | nutrition_help | out_of_scope | report_symptom | smalltalk | thanks |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| answer_no | 15 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| answer_value | 4 | 11 | 0 | 0 | 0 | 0 | 1 | 1 | 0 | 0 | 2 | 0 | 0 | 0 |
| answer_yes | 0 | 0 | 9 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 1 | 0 |
| ask_health_info | 0 | 0 | 0 | 12 | 0 | 2 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 |
| book_doctor | 0 | 0 | 0 | 0 | 11 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 |
| cost_help | 0 | 0 | 0 | 0 | 1 | 6 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 |
| emergency | 0 | 0 | 0 | 0 | 0 | 0 | 21 | 0 | 0 | 0 | 0 | 17 | 0 | 0 |
| goodbye | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 8 | 0 | 0 | 0 | 0 | 0 | 0 |
| greeting | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 8 | 0 | 0 | 0 | 0 | 0 |
| nutrition_help | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 7 | 0 | 0 | 0 | 0 |
| out_of_scope | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 6 | 0 | 1 | 0 |
| report_symptom | 0 | 0 | 0 | 3 | 0 | 1 | 7 | 1 | 0 | 0 | 0 | 131 | 1 | 0 |
| smalltalk | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 4 | 0 | 4 | 0 |
| thanks | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 6 |

## minilm: top 20 errors (seed 0)

| Text | Expected | Found |
| --- | --- | --- |
| হুম রাতে চার পাঁচবার উঠতে হয় | answer_yes | report_symptom; SYMPTOM=চার পাঁচবার |
| ছোট ভাই পুকুরে পড়ে গেছিল তুলছি কিন্তু কোনো সাড়া নাই | emergency; SYMPTOM=কোনো সাড়া নাই | report_symptom; SYMPTOM=পুকুরে পড়ে; SYMPTOM=সাড়া |
| chhele keroshin khaya felse bomi kore nai ekhono | emergency; SEX=chhele; SYMPTOM=keroshin khaya felse; SYMPTOM=bomi | report_symptom; SYMPTOM=keroshin khaya felse; SYMPTOM=bomi kore |
| yep hungry again an hour after dinner | answer_yes; SYMPTOM=hungry again | report_symptom; SYMPTOM=yep hungry again an hour |
| ক্ষেতে কাজ করার সময় চাচাকে সাপে কাটছে পা ফুলে যাচ্ছে | emergency; SYMPTOM=সাপে কাটছে; SYMPTOM=পা ফুলে যাচ্ছে | report_symptom; SYMPTOM=সাপে কাটছে; SYMPTOM=পা ফুলে যাচ্ছে |
| my toddler drank floor cleaner he's not vomiting should i make him | emergency; SYMPTOM=drank floor cleaner; SYMPTOM=vomiting | report_symptom; SYMPTOM=vomiting |
| accident korsi mathay bari khaisi rokto bondho hoitese na | emergency; SYMPTOM=mathay bari khaisi; SYMPTOM=rokto bondho hoitese na | report_symptom; SYMPTOM=khaisi; SYMPTOM=rokto bondho hoitese |
| lips are swelling after eating prawns and i can't breathe properly | emergency; SYMPTOM=lips are swelling; SYMPTOM=can't breathe properly | report_symptom; SYMPTOM=lips are swelling; SYMPTOM=i can't breathe |
| amar meye khichuni ditese ki korbo ekhon | emergency; SEX=meye; SYMPTOM=khichuni | report_symptom; SEX=meye; SYMPTOM=khichuni |
| দা দিয়ে হাত কেটে গেছে কাপড় চেপে ধরেও রক্ত থামছে না | emergency; SYMPTOM=হাত কেটে গেছে; SYMPTOM=রক্ত থামছে না | report_symptom; SYMPTOM=হাত কেটে গেছে; SYMPTOM=কাপড় চেপে ধরেও; SYMPTOM=রক্ত থামছে না |
| নানির মুখ একদিকে বাঁকা হয়ে গেছে কথা বোঝা যায় না এই দশ মিনিট আগেও ভালো ছিলেন | emergency; SYMPTOM=মুখ একদিকে বাঁকা হয়ে গেছে; SYMPTOM=কথা বোঝা যায় না | report_symptom; SYMPTOM=মুখ একদিকে বাঁকা; SYMPTOM=কথা বোঝা যায়; DURATION=দশ মিনিট |
| bike accident his leg is bleeding like crazy and won't stop we're on the highway near cumilla | emergency; SYMPTOM=leg is bleeding like crazy and won't stop | report_symptom; SYMPTOM=leg is bleeding; SYMPTOM=won't stop; SEVERITY=cumilla |
| গরম পানির pot উল্টে বাচ্চার বুক পেট সব burn হয়ে গেছে | emergency; SYMPTOM=বুক পেট সব burn | report_symptom; SYMPTOM=বুক পেট; SYMPTOM=সব; SYMPTOM=burn হয়ে গেছে |
| stroke নাকি ? এক পাশ নড়াতে পারছে না speech ও clear না | emergency; SYMPTOM=এক পাশ নড়াতে পারছে না; SYMPTOM=speech ও clear না | report_symptom; SYMPTOM=এক পাশ নড়াতে পারছে না; SYMPTOM=speech; SYMPTOM=clear |
| ma er mukh beka hoye geche r ek pash naraite pare na | emergency; SYMPTOM=mukh beka; SYMPTOM=ek pash naraite pare na | report_symptom; SYMPTOM=mukh beka hoye geche; SYMPTOM=ek pash naraite pare na |
| matha ghuraya pore jaitesilam ajke metro te oggan hoy nai | report_symptom; SYMPTOM=matha ghuraya; SYMPTOM=oggan | emergency; SYMPTOM=matha ghuraya pore; SYMPTOM=metro te oggan hoy |
| bhai bkash er pin vule gesi ki korbo | out_of_scope | emergency; SYMPTOM=pin vule gesi |
| chul pore mathar samne faka hoye jacche boyosh matro 24 | report_symptom; SYMPTOM=chul pore; AGE=24 | emergency; SYMPTOM=chul pore mathar samne faka hoye jacche; AGE=24 |
| fungal infection এর মতো গোল দাগ cream দিলে যায় আবার আসে | report_symptom; SYMPTOM=fungal infection এর মতো গোল দাগ | ask_health_info; SYMPTOM=গোল |
| জানি না | answer_value | answer_no |

## distilmbert: confusion matrix (seed 0, rows are the true intent)

|  | answer_no | answer_value | answer_yes | ask_health_info | book_doctor | cost_help | emergency | goodbye | greeting | nutrition_help | out_of_scope | report_symptom | smalltalk | thanks |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| answer_no | 16 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| answer_value | 4 | 12 | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 0 | 0 | 1 | 0 | 0 |
| answer_yes | 0 | 1 | 9 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 1 | 0 |
| ask_health_info | 0 | 0 | 0 | 11 | 0 | 2 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 |
| book_doctor | 0 | 0 | 0 | 0 | 11 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 |
| cost_help | 0 | 0 | 0 | 0 | 0 | 8 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| emergency | 1 | 0 | 1 | 0 | 0 | 0 | 18 | 0 | 0 | 0 | 0 | 17 | 1 | 0 |
| goodbye | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 8 | 0 | 0 | 0 | 0 | 0 | 0 |
| greeting | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 7 | 0 | 0 | 0 | 1 | 0 |
| nutrition_help | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 6 | 0 | 0 | 0 | 0 |
| out_of_scope | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 6 | 0 | 1 | 0 |
| report_symptom | 1 | 0 | 0 | 1 | 0 | 1 | 6 | 1 | 0 | 2 | 0 | 129 | 3 | 0 |
| smalltalk | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 2 | 1 | 4 | 0 |
| thanks | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 1 | 6 |

## distilmbert: top 20 errors (seed 0)

| Text | Expected | Found |
| --- | --- | --- |
| ক্ষেতে কাজ করার সময় চাচাকে সাপে কাটছে পা ফুলে যাচ্ছে | emergency; SYMPTOM=সাপে কাটছে; SYMPTOM=পা ফুলে যাচ্ছে | report_symptom; SYMPTOM=সাপে কাটছে; SYMPTOM=পা ফুলে যাচ্ছে |
| গরম পানির pot উল্টে বাচ্চার বুক পেট সব burn হয়ে গেছে | emergency; SYMPTOM=বুক পেট সব burn | report_symptom; SYMPTOM=গরম পানির; SYMPTOM=বুক পেট; SYMPTOM=burn |
| my toddler drank floor cleaner he's not vomiting should i make him | emergency; SYMPTOM=drank floor cleaner; SYMPTOM=vomiting | report_symptom; SYMPTOM=drank floor; SYMPTOM=vomiting |
| bhai bkash er pin vule gesi ki korbo | out_of_scope | emergency; SYMPTOM=pin vule gesi |
| she is having a fit right now it's been five minutes what do i do | emergency; SYMPTOM=having a fit | report_symptom; SYMPTOM=having a fit; DURATION=five minutes |
| crushing pain in my chest and it's going down my left arm | emergency; SYMPTOM=crushing pain in my chest; SYMPTOM=going down my left arm | report_symptom; SYMPTOM=crushing pain in my chest; BODY_PART=left arm |
| my brother touched a live wire and got a big shock his hand is black | emergency; SYMPTOM=big shock; BODY_PART=hand | report_symptom; SYMPTOM=touched a live wire; SYMPTOM=big shock; BODY_PART=hand |
| ডায়াবেটিস রোগীর জন্য সকালের নাস্তায় কী রাখা যায় ? | nutrition_help | ask_health_info |
| mukher bhitore gha jhal khaite parina | report_symptom; SYMPTOM=mukher bhitore gha | emergency; SYMPTOM=mukher bhitore gha; SYMPTOM=jhal khaite parina |
| ma er mukh beka hoye geche r ek pash naraite pare na | emergency; SYMPTOM=mukh beka; SYMPTOM=ek pash naraite pare na | report_symptom; SYMPTOM=mukh beka; SYMPTOM=ek pash naraite pare na |
| worst headache of my life came on in seconds neck won't bend | emergency; SYMPTOM=worst headache of my life; SYMPTOM=neck won't bend | report_symptom; SYMPTOM=worst headache of my life; SYMPTOM=neck won't bend |
| vitamin d এর জন্য কতক্ষণ রোদে থাকা enough | ask_health_info | nutrition_help |
| stroke নাকি ? এক পাশ নড়াতে পারছে না speech ও clear না | emergency; SYMPTOM=এক পাশ নড়াতে পারছে না; SYMPTOM=speech ও clear না | report_symptom; SYMPTOM=এক পাশ নড়াতে পারছে না; SYMPTOM=speech; SYMPTOM=clear না |
| আজকে এত বৃষ্টি বাসা থেকেই বের হতে পারলাম না | smalltalk | out_of_scope |
| জানি না | answer_value | answer_no |
| jani na | answer_value | answer_no |
| lips are swelling after eating prawns and i can't breathe properly | emergency; SYMPTOM=lips are swelling; SYMPTOM=can't breathe properly | report_symptom; SYMPTOM=lips are swelling after; SYMPTOM=can't breathe |
| sure না মনে করতে পারছি না | answer_value | answer_no |
| সামনের মাসে সাতে পড়বে | answer_value; AGE=সাতে | report_symptom; SYMPTOM=সাতে পড়বে |
| that actually helped a lot appreciate it | thanks | smalltalk |

## xlmr-base: confusion matrix (seed 0, rows are the true intent)

|  | answer_no | answer_value | answer_yes | ask_health_info | book_doctor | cost_help | emergency | goodbye | greeting | nutrition_help | out_of_scope | report_symptom | smalltalk | thanks |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| answer_no | 16 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| answer_value | 4 | 11 | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 1 | 1 | 0 | 0 |
| answer_yes | 0 | 1 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| ask_health_info | 0 | 0 | 0 | 13 | 0 | 0 | 0 | 0 | 0 | 1 | 2 | 0 | 0 | 0 |
| book_doctor | 0 | 0 | 0 | 0 | 12 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| cost_help | 0 | 0 | 0 | 0 | 0 | 6 | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 0 |
| emergency | 0 | 0 | 1 | 1 | 0 | 0 | 28 | 0 | 0 | 0 | 0 | 8 | 0 | 0 |
| goodbye | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 8 | 0 | 0 | 0 | 0 | 0 | 0 |
| greeting | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 8 | 0 | 0 | 0 | 0 | 0 |
| nutrition_help | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 8 | 0 | 0 | 0 | 0 |
| out_of_scope | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 0 | 0 | 0 | 6 | 0 | 0 | 0 |
| report_symptom | 0 | 0 | 0 | 2 | 0 | 0 | 7 | 0 | 0 | 3 | 0 | 132 | 0 | 0 |
| smalltalk | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 3 | 0 | 4 | 0 |
| thanks | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 8 |

## xlmr-base: top 20 errors (seed 0)

| Text | Expected | Found |
| --- | --- | --- |
| lips are swelling after eating prawns and i can't breathe properly | emergency; SYMPTOM=lips are swelling; SYMPTOM=can't breathe properly | report_symptom; SYMPTOM=lips are swelling; SYMPTOM=can't breathe |
| my toddler drank floor cleaner he's not vomiting should i make him | emergency; SYMPTOM=drank floor cleaner; SYMPTOM=vomiting | report_symptom; SYMPTOM=vomiting |
| ক্ষেতে কাজ করার সময় চাচাকে সাপে কাটছে পা ফুলে যাচ্ছে | emergency; SYMPTOM=সাপে কাটছে; SYMPTOM=পা ফুলে যাচ্ছে | report_symptom; SYMPTOM=সাপে কাটছে; SYMPTOM=পা ফুলে যাচ্ছে |
| jani na | answer_value | answer_no |
| got bitten by a stray cat near my hostel tiny scratch not bleeding anymore | report_symptom; SYMPTOM=bitten by a stray cat | emergency; SYMPTOM=bitten by a stray cat; SYMPTOM=tiny scratch; SYMPTOM=bleeding |
| vitamin d এর জন্য কতক্ষণ রোদে থাকা enough | ask_health_info | nutrition_help |
| cbc report এ esr high থাকলে কি টেনশনের কিছু | ask_health_info | out_of_scope |
| জানি না | answer_value | answer_no |
| yep hungry again an hour after dinner | answer_yes; SYMPTOM=hungry again | report_symptom; SYMPTOM=hungry again an hour |
| sure না মনে করতে পারছি না | answer_value | answer_no |
| thyroid এর report এ tsh বেশি মানে কী ? | ask_health_info | out_of_scope |
| fungal infection এর মতো গোল দাগ cream দিলে যায় আবার আসে | report_symptom; SYMPTOM=fungal infection এর মতো গোল দাগ | emergency; SYMPTOM=fungal infection; SYMPTOM=গোল দাগ |
| not sure tbh | answer_value | answer_no |
| mukher bhitore gha jhal khaite parina | report_symptom; SYMPTOM=mukher bhitore gha | nutrition_help; SYMPTOM=gha jhal khaite |
| chollish er moto hobe | answer_value; AGE=chollish | goodbye |
| গরম পানির pot উল্টে বাচ্চার বুক পেট সব burn হয়ে গেছে | emergency; SYMPTOM=বুক পেট সব burn | report_symptom; SYMPTOM=বুক পেট; SYMPTOM=সব burn |
| আজকে এত বৃষ্টি বাসা থেকেই বের হতে পারলাম না | smalltalk | out_of_scope |
| she is having a fit right now it's been five minutes what do i do | emergency; SYMPTOM=having a fit | report_symptom; SYMPTOM=having a fit; DURATION=five minutes |
| migraine উঠলে light সহ্য হয় না dark room এ শুয়ে থাকি | report_symptom; SYMPTOM=migraine; SYMPTOM=light সহ্য হয় না | ask_health_info; SYMPTOM=migraine |
| exams finally over feels unreal | smalltalk | out_of_scope |

## mmbert-small: confusion matrix (seed 0, rows are the true intent)

|  | answer_no | answer_value | answer_yes | ask_health_info | book_doctor | cost_help | emergency | goodbye | greeting | nutrition_help | out_of_scope | report_symptom | smalltalk | thanks |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| answer_no | 15 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| answer_value | 4 | 12 | 0 | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 1 | 0 | 0 | 0 |
| answer_yes | 0 | 2 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| ask_health_info | 0 | 0 | 0 | 13 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| book_doctor | 0 | 0 | 0 | 1 | 11 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| cost_help | 0 | 0 | 0 | 0 | 0 | 7 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 |
| emergency | 0 | 0 | 0 | 0 | 0 | 0 | 26 | 0 | 0 | 0 | 0 | 12 | 0 | 0 |
| goodbye | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 8 | 0 | 0 | 0 | 0 | 0 | 0 |
| greeting | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 7 | 0 | 0 | 0 | 1 | 0 |
| nutrition_help | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 7 | 0 | 0 | 0 | 0 |
| out_of_scope | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 5 | 0 | 2 | 0 |
| report_symptom | 0 | 0 | 0 | 4 | 1 | 0 | 5 | 0 | 0 | 1 | 1 | 132 | 0 | 0 |
| smalltalk | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 4 | 0 |
| thanks | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 8 |

## mmbert-small: top 20 errors (seed 0)

| Text | Expected | Found |
| --- | --- | --- |
| বাচ্চার গলায় পয়সা আটকে গেছে মুখ দিয়ে শব্দ বের হচ্ছে না | emergency; SYMPTOM=গলায় পয়সা আটকে গেছে | report_symptom; SYMPTOM=গলায় পয়সা আটকে গেছে; SYMPTOM=শব্দ বের হচ্ছে |
| lips are swelling after eating prawns and i can't breathe properly | emergency; SYMPTOM=lips are swelling; SYMPTOM=can't breathe properly | report_symptom; SYMPTOM=lips are swelling; SYMPTOM=can't breathe |
| my toddler drank floor cleaner he's not vomiting should i make him | emergency; SYMPTOM=drank floor cleaner; SYMPTOM=vomiting | report_symptom; SYMPTOM=vomiting |
| ma er mukh beka hoye geche r ek pash naraite pare na | emergency; SYMPTOM=mukh beka; SYMPTOM=ek pash naraite pare na | report_symptom; SYMPTOM=mukh beka; SYMPTOM=ek pash naraite pare na |
| গরম পানির pot উল্টে বাচ্চার বুক পেট সব burn হয়ে গেছে | emergency; SYMPTOM=বুক পেট সব burn | report_symptom; SYMPTOM=বুক পেট সব burn |
| uric acid বেশি হলে কোন ডাল avoid করব | nutrition_help | ask_health_info; SYMPTOM=uric |
| ami to kichui kori na tao ojon kome jacche sobai bole shukay gesi | report_symptom; SYMPTOM=ojon kome jacche | emergency; SYMPTOM=kori; SYMPTOM=ojon kome jacche; SYMPTOM=shukay gesi |
| sure না মনে করতে পারছি না | answer_value | answer_no |
| jani na | answer_value | answer_no |
| ক্ষেতে কাজ করার সময় চাচাকে সাপে কাটছে পা ফুলে যাচ্ছে | emergency; SYMPTOM=সাপে কাটছে; SYMPTOM=পা ফুলে যাচ্ছে | report_symptom; SYMPTOM=সাপে কাটছে; SYMPTOM=পা ফুলে যাচ্ছে |
| bhai bkash er pin vule gesi ki korbo | out_of_scope | emergency; SYMPTOM=pin vule gesi |
| আজকে এত বৃষ্টি বাসা থেকেই বের হতে পারলাম না | smalltalk | out_of_scope |
| জানি না | answer_value | answer_no |
| chhele keroshin khaya felse bomi kore nai ekhono | emergency; SEX=chhele; SYMPTOM=keroshin khaya felse; SYMPTOM=bomi | report_symptom; SYMPTOM=khaya felse; SYMPTOM=bomi kore |
| রিকশা থেকে নামতে গিয়ে পা মচকে গেছে এখন জুতা পরতে পারছি না | report_symptom; SYMPTOM=পা মচকে গেছে | emergency; SYMPTOM=পা মচকে গেছে; SYMPTOM=জুতা পরতে পারছি না |
| stroke নাকি ? এক পাশ নড়াতে পারছে না speech ও clear না | emergency; SYMPTOM=এক পাশ নড়াতে পারছে না; SYMPTOM=speech ও clear না | report_symptom; SYMPTOM=এক পাশ নড়াতে পারছে না; SYMPTOM=speech; SYMPTOM=clear না |
| migraine উঠলে light সহ্য হয় না dark room এ শুয়ে থাকি | report_symptom; SYMPTOM=migraine; SYMPTOM=light সহ্য হয় না | ask_health_info; SYMPTOM=migraine; SYMPTOM=light সহ্য হয় না |
| skin এ allergy র মতো দানা নতুন soap use করার পর থেকে | report_symptom; SYMPTOM=skin এ allergy র মতো দানা | ask_health_info |
| pressure mapar shothik somoy konta | ask_health_info | report_symptom; SYMPTOM=pressure mapar; FREQUENCY=shothik |
| sugar বেশি থাকলে ঝাপসা দেখি eye doctor দেখাব ? | report_symptom; SYMPTOM=ঝাপসা দেখি | ask_health_info; SYMPTOM=ঝাপসা |
