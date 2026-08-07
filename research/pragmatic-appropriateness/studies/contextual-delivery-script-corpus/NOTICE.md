# Attribution and modification notice

## XPersona

This study includes Korean validation/test dialogue excerpts from:

> Zhaojiang Lin, Zihan Liu, Genta Indra Winata, Samuel Cahyawijaya,
> Andrea Madotto, Yejin Bang, Etsuko Ishii, and Pascale Fung. 2021.
> XPersona: Evaluating Multilingual Personalized Chatbot.

- Pinned project and dataset revision:
  https://github.com/HLTCHKUST/Xpersona/tree/1da049a1bbf3b01548f98cc23ba75ef871416e50
- Paper: https://aclanthology.org/2021.nlp4convai-1.10/
- Repository license notice: MIT,
  https://github.com/HLTCHKUST/Xpersona/blob/1da049a1bbf3b01548f98cc23ba75ef871416e50/LICENSE
- Preserved MIT notice: [`licenses/XPERSONA-MIT.txt`](licenses/XPERSONA-MIT.txt)

Because this project treats the repository MIT notice as part of its reuse basis,
redistribution of these XPersona-derived records, or a substantial portion of them,
must include `licenses/XPERSONA-MIT.txt` unchanged. A link to the upstream license is
provenance information; it is not used here as a substitute for carrying the preserved
copyright and permission notice with a redistribution.

The XPersona repository describes the dataset as an extension of PersonaChat/ConvAI2.
The upstream PersonaChat license documentation is CC BY 4.0:

- https://raw.githubusercontent.com/facebookresearch/ParlAI/a29567f7ce76992fd1f03c51ba9e3b155a37ea51/parlai/tasks/personachat/LICENSE_DOCUMENTATION

Upstream PersonaChat citation:

> Saizheng Zhang, Emily Dinan, Jack Urbanek, Arthur Szlam, Douwe Kiela, and
> Jason Weston. 2018. Personalizing Dialogue Agents: I have a dog, do you
> have pets too? https://arxiv.org/abs/1801.07243

This project conservatively retains both notices. Each redistributed candidate includes
the source URL, split, record index, source-file and record hashes, and its attribution
text in `artifacts/manifests/xpersona_ko.license-ledger.v1.tsv`.

## Changes made by this project

- Downloaded the Korean human-annotated validation and test JSON files on 2026-08-03.
- Flattened each alternating dialogue pair into speaker A/B turns without changing text.
- Preserved all 599 source conversations in a source JSONL layer.
- Selected 150 records from each split and extracted the highest-ranked contiguous eight turns,
  producing 300 TTS candidates.
- Added provenance, hashes, automated QC flags, empty annotation fields, and a pending
  TTS plan. No source sentence was automatically corrected or paraphrased.

Later normalization must be stored in `norm` with an operation log. TTS-specific text
must be stored in `tts_input`; neither may overwrite `raw`.

The notices above document the project's reuse basis and are not legal advice.
