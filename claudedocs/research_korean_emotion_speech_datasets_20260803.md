# Korean emotion-speech dataset acquisition review

## Executive summary

Hi,KIA is retained for future speaker identification/verification research, but its repeated
wake-word design is excluded from evidence about general Korean speech emotion recognition.

The immediately usable controlled SER corpus is AI-Hub 286. A verified local copy already
exists with 22,087 WAV/transcript pairs, seven emotion classes, and approximately 37.4 hours
of audio. It contains varied sentences but only one professional female speaker, so it is
appropriate for controlled acoustic-emotion experiments rather than speaker-generalization
claims.

The next acquisition priorities are:

1. AI-Hub 263 for natural, multi-speaker conversational emotion recognition.
2. KESDy18 for acted, multi-speaker categorical emotion and arousal/valence evaluation.
3. K-EmoCon for natural continuous emotion research if restricted access is approved; note
   that the debates are reported as English-language despite being collected in Korea, so it
   is not a Korean-language corpus.

## Verified candidates

### AI-Hub 263 — preferred natural Korean corpus

- Korean conversational WAV audio, 16-bit/48 kHz.
- 43,991 published utterances across three releases.
- Seven emotions: happiness, anger, disgust, fear, neutral, sadness, surprise.
- Five-person emotion annotation; metadata includes situation, ASR text, gender, and age.
- Requires an AI-Hub account, domestic-user eligibility, and download approval.
- Official source: https://aihub.or.kr/aihubdata/data/view.do?aihubDataSe=extrldata&dataSetSn=263

### KESDy18 — preferred controlled multi-speaker corpus

- 2,880 WAV files from 30 voice actors uttering 20 sentences.
- Four elicited emotions: anger, happiness, neutral, sadness.
- Six external annotators supplied seven-way categorical labels plus 1–5 arousal and valence.
- 207.7 MB; ETRI login, signed EULA, and provider approval required.
- Official source: https://epretx.etri.re.kr/dataDetail?id=241&lang=en

### AI-Hub 286 — available controlled baseline

- 22,087 WAV/transcript pairs, seven emotions, approximately 37.4 hours.
- 6,665 normalized transcript variants; unlike Hi,KIA, utterances are not one repeated phrase.
- One professional female speaker, so speaker-independent evaluation is impossible.
- Verified archive SHA-256:
  `729043795338934588d237a3edfaa0294c2fec9cb65c658fc17511ae0fe0c6c6`.
- Official source: https://aihub.or.kr/aihubdata/data/view.do?dataSetSn=286

### K-EmoCon — restricted and not Korean-language speech

- Natural paired debates with continuous 5-second emotion annotations and multimodal signals.
- 32 participants and multiple annotation perspectives.
- Restricted Zenodo access requiring a request form.
- Later research describes the debate speech as English-language, so it does not satisfy the
  Korean-audio requirement even though the study was conducted in Korea.
- Official source: https://zenodo.org/records/3762962

## Local acquisition state

- Hi,KIA remains under `datasets/raw/hi_kia/` for speaker research.
- AI-Hub 286 is linked locally at
  `datasets/raw/aihub_286_emotional_speech_tts/` without duplicating 4.1 GB.
- Its local manifest is generated at
  `datasets/manifests/aihub_286_emotional_speech_tts.tsv` with 22,087 rows.

## Confidence

- High: local AI-Hub 286 counts, checksum, and audio availability.
- High: AI-Hub 263 and KESDy18 descriptions and access requirements from official pages.
- Medium: final archive/storage needs for AI-Hub 263 because the page does not expose a
  complete downloadable file list before approval.
