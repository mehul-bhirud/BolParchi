# Language templates

Every sentence a patient hears or reads is built from this file. No other source of patient-facing text is allowed.

## 1. Review status

| Code | Language | Status | Shown to speaker as |
|---|---|---|---|
| `hi` | Hindi | Drafted here; **must be read by a fluent team member before release** | Reviewed, once checked |
| `mr` | Marathi | Drafted here; **must be read by a fluent team member before release** | Reviewed, once checked |
| `en` | English | Final | Reviewed |
| `bn` | Bengali | Drafted here; no native review available | "Unreviewed" label on the language button |

The drafts were written without a native-speaker check. Treat every non-English line as **VERIFY**. If a line is corrected, correct it here first, then in `app/patterns/`.

## 2. Design rules for patterns

1. **Short fragments, not full sentences.** Fragments avoid gender and number agreement between the medicine form and the verb, which is where template text goes wrong in Indian languages.
2. **One fact per line.** Each line is spoken as its own utterance with a pause after it.
3. **Closed word lists.** Amounts, times, food relations and reasons come only from the tables below.
4. **Digits for day counts.** Durations use digits and rely on the voice to read them. Amounts use words. **VERIFY** digit reading in each voice.
5. **Native script** for Hindi, Marathi and Bengali.
6. **Medicine name** is spoken from the drug list's spoken form when one exists, else exactly as heard.

## 3. Line order per medicine

1. Number and name
2. Amount and times of day
3. Food
4. Duration, or continue
5. As needed, then daily limit

Lines whose data is empty are skipped. A special medicine has only line 1 followed by the special line.

## 4. Patterns

`{n}` number word, `{name}` medicine name, `{amount}` amount word, `{unit}` unit word, `{times}` joined times, `{days}` digits, `{max}` number word, `{reason}` reason phrase.

| Line | English | Hindi | Marathi | Bengali |
|---|---|---|---|---|
| Number and name | Medicine number {n}: {name}. | दवा नंबर {n}: {name}। | औषध क्रमांक {n}: {name}. | ওষুধ নম্বর {n}: {name}। |
| Number only (private card) | Medicine number {n}. | दवा नंबर {n}। | औषध क्रमांक {n}. | ওষুধ নম্বর {n}। |
| Amount and times | {amount} {unit}, {times}. | {amount} {unit}, {times}। | {amount} {unit}, {times}. | {amount} {unit}, {times}। |
| Amount only | {amount} {unit}. | {amount} {unit}। | {amount} {unit}. | {amount} {unit}। |
| Times only | {times}. | {times}। | {times}. | {times}। |
| Food: empty stomach | On an empty stomach. | खाली पेट। | उपाशी पोटी. | খালি পেটে। |
| Food: before | Before food. | खाना खाने से पहले। | जेवणाआधी. | খাওয়ার আগে। |
| Food: after | After food. | खाना खाने के बाद। | जेवणानंतर. | খাওয়ার পরে। |
| Food: with | With food. | खाने के साथ। | जेवणासोबत. | খাবারের সাথে। |
| Duration | For {days} days. | {days} दिन तक। | {days} दिवस. | {days} দিন। |
| Duration, one day | For 1 day. | 1 दिन। | 1 दिवस. | 1 দিন। |
| Continue | Keep taking this every day. | यह दवा रोज़ जारी रखनी है। | हे औषध रोज चालू ठेवायचे आहे. | এই ওষুধ রোজ চালিয়ে যেতে হবে। |
| As needed, no reason | Only when needed. | सिर्फ़ ज़रूरत पड़ने पर। | फक्त गरज असेल तेव्हा. | শুধু দরকার হলে। |
| As needed, with reason | Only {reason}. | सिर्फ़ {reason}। | फक्त {reason}. | শুধু {reason}। |
| Daily limit | Not more than {max} in a day. | दिन में {max} से ज़्यादा नहीं। | दिवसातून {max} पेक्षा जास्त नाही. | দিনে {max} বারের বেশি নয়। |
| Special | This medicine has a special schedule. Please ask your doctor or chemist. | इस दवा का तरीका अलग है। डॉक्टर या केमिस्ट से पूछ लें। | या औषधाची पद्धत वेगळी आहे. डॉक्टर किंवा केमिस्टला विचारा. | এই ওষুধের নিয়ম আলাদা। ডাক্তার বা কেমিস্টকে জিজ্ঞাসা করুন। |

When `bedtime` is true, the bedtime phrase from table 5.3 replaces the night phrase inside `{times}`. There is no separate bedtime line.

English number words are lower-case except at the start of a line.

## 5. Closed word lists

### 5.1 Number words (for `{n}`, `{amount}`, `{max}`)

| Value | English | Hindi | Marathi | Bengali |
|---|---|---|---|---|
| 0.5 | Half | आधी | अर्धी | অর্ধেক |
| 1 | One | एक | एक | একটি |
| 1.5 | One and a half | डेढ़ | दीड | দেড় |
| 2 | Two | दो | दोन | দুটি |
| 2.5 | Two and a half | ढाई | अडीच | আড়াই |
| 3 | Three | तीन | तीन | তিনটি |
| 4 | Four | चार | चार | চারটি |
| 5 | Five | पाँच | पाच | পাঁচটি |
| 6 | Six | छह | सहा | ছয়টি |
| 7 | Seven | सात | सात | সাতটি |
| 8 | Eight | आठ | आठ | আটটি |
| 9 | Nine | नौ | नऊ | নয়টি |
| 10 | Ten | दस | दहा | দশটি |

- For `{n}` (card position) and `{max}` in Bengali, use the plain numeral words: এক, দুই, তিন, চার, পাঁচ, ছয়, সাত, আট, নয়, দশ. The forms in the table carry a counting suffix and are for amounts only.
- An amount not in this table (for example 12 ml) is written in digits.
- The half forms above agree with "tablet" in Hindi and Marathi. For other units use digits `0.5` and flag for review. **VERIFY.**

### 5.2 Unit words

| Unit | English (one / many) | Hindi | Marathi | Bengali |
|---|---|---|---|---|
| tablet | tablet / tablets | गोली | गोळी | ট্যাবলেট |
| capsule | capsule / capsules | कैप्सूल | कॅप्सूल | ক্যাপসুল |
| ml | ml | एम एल | एम एल | এম এল |
| spoon | spoon / spoons | चम्मच | चमचा | চামচ |
| drops | drop / drops | बूँद | थेंब | ফোঁটা |
| puff | puff / puffs | पफ़ | पफ | পাফ |
| application | application | बार लगाना | वेळा लावणे | বার লাগানো |

- English uses the plural when the amount is greater than 1.
- A confirmed card always has a unit when it has an amount: the `unit_missing` flag blocks Confirm otherwise. If an item still arrives with an amount and no unit, speak the amount alone.

### 5.3 Times of day (for `{times}`)

| Slot | English | Hindi | Marathi | Bengali |
|---|---|---|---|---|
| morning | in the morning | सुबह | सकाळी | সকালে |
| afternoon | in the afternoon | दोपहर | दुपारी | দুপুরে |
| evening | in the evening | शाम | संध्याकाळी | সন্ধ্যায় |
| night | at night | रात को | रात्री | রাতে |
| night, with bedtime | at night before sleeping | रात को सोने से पहले | रात्री झोपण्यापूर्वी | রাতে ঘুমানোর আগে |
| joining word | and | और | आणि | এবং |

Join rule: one slot alone; two slots joined by the joining word; three or four separated by commas with the joining word before the last. Always in the order morning, afternoon, evening, night.

### 5.4 Reasons (for `{reason}`)

| Reason | English | Hindi | Marathi | Bengali |
|---|---|---|---|---|
| fever | when there is fever | बुखार होने पर | ताप आल्यावर | জ্বর হলে |
| pain | when there is pain | दर्द होने पर | दुखत असेल तेव्हा | ব্যথা হলে |
| acidity | when there is acidity | एसिडिटी होने पर | ॲसिडिटी झाल्यावर | অ্যাসিডিটি হলে |
| cough | when there is cough | खाँसी होने पर | खोकला आल्यावर | কাশি হলে |
| vomiting | when there is vomiting | उल्टी होने पर | उलटी झाल्यावर | বমি হলে |

## 6. Page-level text

| Use | English | Hindi | Marathi | Bengali |
|---|---|---|---|---|
| Opening, source `clinician` | Your medicines, as told by your doctor. | आपकी दवाइयाँ, जैसा डॉक्टर ने बताया। | तुमची औषधे, डॉक्टरांनी सांगितल्याप्रमाणे. | আপনার ওষুধ, ডাক্তার যেমন বলেছেন। |
| Opening, source `family_confirmed` | Your medicines. Your family wrote this down and checked it with the doctor or chemist. | आपकी दवाइयाँ। परिवार ने लिखा है और डॉक्टर या केमिस्ट से जाँच लिया है। | तुमची औषधे. कुटुंबाने लिहिले आहे आणि डॉक्टर किंवा केमिस्टकडून तपासले आहे. | আপনার ওষুধ। পরিবার লিখেছে এবং ডাক্তার বা কেমিস্টের কাছে মিলিয়ে নিয়েছে। |
| Opening, source `family_unconfirmed` | Your medicines. Your family wrote this from memory. Please check once with your doctor or chemist. | आपकी दवाइयाँ। परिवार ने याद से लिखा है। एक बार डॉक्टर या केमिस्ट से जाँच लें। | तुमची औषधे. कुटुंबाने आठवणीने लिहिले आहे. एकदा डॉक्टर किंवा केमिस्टकडून तपासून घ्या. | আপনার ওষুধ। পরিবার মনে করে লিখেছে। একবার ডাক্তার বা কেমিস্টের কাছে মিলিয়ে নিন। |
| Card closing line | If anything is unclear, ask your doctor or chemist. | कुछ समझ न आए तो डॉक्टर या केमिस्ट से पूछ लें। | काही समजले नाही तर डॉक्टर किंवा केमिस्टला विचारा. | কিছু না বুঝলে ডাক্তার বা কেমিস্টকে জিজ্ঞাসা করুন। |
| Self-check question | Medicine number {n}: when do you take it? | दवा नंबर {n} कब लेनी है? | औषध क्रमांक {n} कधी घ्यायचे? | ওষুধ নম্বর {n} কখন খেতে হবে? |
| Self-check right | Correct. | सही। | बरोबर. | ঠিক। |
| Self-check wrong | Listen once more. | एक बार फिर सुनिए। | पुन्हा एकदा ऐका. | আর একবার শুনুন। |
| No voice on this phone | Sound is not available on this phone. | इस फ़ोन में आवाज़ उपलब्ध नहीं है। | या फोनमध्ये आवाज उपलब्ध नाही. | এই ফোনে শব্দ পাওয়া যাচ্ছে না। |
| Card not found | This card was not found. | यह पर्ची नहीं मिली। | ही पर्ची सापडली नाही. | এই পর্চি পাওয়া যায়নি। |

The closing line points back to the human. It is not advice.

The opening line is chosen by the card's `source`. It is spoken first on "play all" and shown at the top of the patient page. The unconfirmed opening must never be shortened or skipped.

Fixture S9: opening line for language `hi` and source `family_unconfirmed` equals the Hindi cell in the table above, exactly.

## 7. Fixture cards

These are required tests for `sentences.py`. Input items use the fields from `docs/architecture/technical-design.md` section 4.1.

### S1. Item: n 1, name `Pan 40`, amount 1 tablet, morning, empty_stomach, 5 days

| Language | Expected lines |
|---|---|
| en | Medicine number one: Pan 40. / One tablet, in the morning. / On an empty stomach. / For 5 days. |
| hi | दवा नंबर एक: Pan 40। / एक गोली, सुबह। / खाली पेट। / 5 दिन तक। |
| mr | औषध क्रमांक एक: Pan 40. / एक गोळी, सकाळी. / उपाशी पोटी. / 5 दिवस. |
| bn | ওষুধ নম্বর এক: Pan 40। / একটি ট্যাবলেট, সকালে। / খালি পেটে। / 5 দিন। |

### S2. Item: n 2, name `Augmentin 625`, amount 1 tablet, morning and night, after, 5 days

| Language | Expected lines |
|---|---|
| en | Medicine number two: Augmentin 625. / One tablet, in the morning and at night. / After food. / For 5 days. |
| hi | दवा नंबर दो: Augmentin 625। / एक गोली, सुबह और रात को। / खाना खाने के बाद। / 5 दिन तक। |

### S3. Item: n 3, name `Crocin 650`, amount 1 tablet, as_needed, reason fever, max_per_day 3

| Language | Expected lines |
|---|---|
| en | Medicine number three: Crocin 650. / One tablet. / Only when there is fever. / Not more than three in a day. |
| hi | दवा नंबर तीन: Crocin 650। / एक गोली। / सिर्फ़ बुखार होने पर। / दिन में तीन से ज़्यादा नहीं। |

### S4. Item: n 1, name `Ascoril syrup`, amount 10 ml, morning, afternoon, night, 5 days

| Language | Expected lines |
|---|---|
| en | Medicine number one: Ascoril syrup. / 10 ml, in the morning, in the afternoon and at night. / For 5 days. |
| hi | दवा नंबर एक: Ascoril syrup। / 10 एम एल, सुबह, दोपहर और रात को। / 5 दिन तक। |

### S5. Item: n 1, name `Montair LC`, amount 1 tablet, night with bedtime, 10 days

| Language | Expected lines |
|---|---|
| en | Medicine number one: Montair LC. / One tablet, at night before sleeping. / For 10 days. |
| hi | दवा नंबर एक: Montair LC। / एक गोली, रात को सोने से पहले। / 10 दिन तक। |

### S6. Item: n 1, name `Telma 40`, amount 1, unit tablet with `unit_source` `list`, morning, continue

| Language | Expected lines |
|---|---|
| en | Medicine number one: Telma 40. / One tablet, in the morning. / Keep taking this every day. |
| hi | दवा नंबर एक: Telma 40। / एक गोली, सुबह। / यह दवा रोज़ जारी रखनी है। |

### S7. Item: n 2, name `Folitrax 10`, special true

| Language | Expected lines |
|---|---|
| en | Medicine number two: Folitrax 10. / This medicine has a special schedule. Please ask your doctor or chemist. |
| hi | दवा नंबर दो: Folitrax 10। / इस दवा का तरीका अलग है। डॉक्टर या केमिस्ट से पूछ लें। |

### S8. Item: n 1, name `Pan 40`, amount 1 tablet, morning, duration marked "not said"

| Language | Expected lines |
|---|---|
| en | Medicine number one: Pan 40. / One tablet, in the morning. |

### S10. Private card. Item: n 1, name blanked, amount 1 tablet, morning, empty_stomach, 5 days

| Language | Expected lines |
|---|---|
| en | Medicine number one. / One tablet, in the morning. / On an empty stomach. / For 5 days. |
| hi | दवा नंबर एक। / एक गोली, सुबह। / खाली पेट। / 5 दिन तक। |

## 8. Self-check answer key

The correct answer for a medicine is the set of its true slots. The patient taps one or more of the four icons, then a "done" icon. The answer is right only when the tapped set equals the true set. Medicines that are as-needed or special have no self-check question.
