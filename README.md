# Naija-MFA v0.1 — development starter (not trained weights)

Target: MFA 3.3.8 legacy Kaldi workflow, Python 3.9+, FFmpeg/FFprobe. Run inside the existing MFA conda environment on macOS. The input is `~/Documents/UD_Naija-NSC` with its three `.conllu` files and `Audio_WAV/` containing WAVs named after sound URL stems. No original files are modified. Review rights to train and distribute model weights separately from the UD annotation license.

## 1. Prepare data

```bash
conda activate aligner
mfa version
cd ~/Downloads/Naija_MFA_Starter
ROOT="$HOME/Documents/UD_Naija-NSC"
WORK="$ROOT/Naija_MFA_v01"
python3 prepare.py --root "$ROOT" --out "$WORK"
```

The script uses annotated token timing ranges (not full-file TXT concatenations), skips missing metadata, invalid timings, segments longer than 30 s and detected cross-speaker overlaps, and outputs 16 kHz mono WAV/LAB pairs. It partitions connected speaker–recording groups by approximate duration (70/15/15), keeping shared recordings and identified speakers together. Check that speaker IDs are genuine globally unique individual identifiers, not session-local labels or multiple speakers in one ID. Verify timing coverage, clipping, unlabelled overlap, normalized numbers and non-speech markers by listening to samples; normalization is provisional. Inspect manifest.csv, rejected.csv and vocab files. If a run fails, use a fresh work path; do not reuse a partially populated corpus. For acoustic measurements preserve the original-rate WAVs; the 16 kHz clips are training copies only.

## 2. Lexicon preparation

```bash
mfa model download dictionary english_nigeria_mfa
mfa model download acoustic english_mfa
mfa model download g2p english_nigeria_mfa
find "$HOME" -type f -name 'english_nigeria_mfa.dict' 2>/dev/null
```

Set BASE to the actual printed path (if absent, inspect the MFA download output for its location). Then:

```bash
BASE='/actual/path/to/english_nigeria_mfa.dict'
python3 lexicon.py --work "$WORK" --base "$BASE"
# Only if oov_train.txt is nonempty:
mfa g2p "$WORK/oov_train.txt" english_nigeria_mfa "$WORK/g2p_candidates.dict" --clean
python3 lexicon.py --work "$WORK" --base "$BASE" --g2p "$WORK/g2p_candidates.dict"
```

Inspect `lexicon_review.csv` sorted by training frequency. Obtain the published Naija pronunciation resource (SPPAS or NaijaSynCor-Prosody) if available and permitted; convert symbols to explicit space-separated MFA phones with a documented mapping, then listen to training examples. Correct high-frequency Pidgin forms EVEN IF they are present in the English dictionary. Enter accepted entries into `$WORK/reviewed_pidgin.dict`, one word then a tab then a space-separated phone sequence, repeated word on separate lines for variants. English G2P output is a proposal, not verified Pidgin. The included seed_review.tsv is illustrative only; not a validated dictionary, and is not automatically imported. Review base pronunciations and number normalization. The tool will not automatically accept G2P output or unresolved training OOVs. It strips numeric pronunciation probabilities from base entries so all variants have default weighting. The conservative inventory check uses the base dictionary; verify compatibility with the actual acoustic model via MFA validation. For a truly independent Pidgin phone inventory use a separate native dictionary and scratch model; this starter compares models using one compatible lexicon, not a complete phonological inventory.

```bash
python3 lexicon.py --work "$WORK" --base "$BASE" --reviewed "$WORK/reviewed_pidgin.dict" --finalize
```

Resolve remaining dev/test OOVs using a fixed external lexicon or predeclared rules; do not use test audio or reference phones to tune the dictionary. The script reports coverage for each split. Do not interpret OOV alignments as valid phones. For scratch training, inspect which phones actually occur in the training words; rarely observed or unseen base phones may be unreliable or unsupported. Keep a common supported inventory for a fair comparison, and report any exclusions.

## 3. Training and development alignment

```bash
bash train.sh "$WORK" 4
```

The script validates the corpus, asks for explicit approval after you inspect the logs, adapts English MFA, trains a new legacy MFA model, then aligns the dev data with all three models and the same lexicon. If one fails, inspect logs before rerunning individual commands. Archive version, dataset commit (`git -C "$ROOT" rev-parse HEAD`), model versions, lexicon hash and corpus manifest. The scratch training run may be impractical with a small or sparse training corpus. Use adaptation first if necessary.

## 4. Evaluation and local installation

Create independent manually corrected word and phone TextGrids for sampled dev and test clips, matching relative clip paths, with annotators blinded to system output where possible. Use dev to select the model; freeze lexicon, settings and scoring before the held-out test. Do not assume published automatic alignments are gold. Use the same test segments and dictionary for all systems; report failed utterances, OOV rates, phone/word label mismatches, boundary MAE and signed errors, proportions within 10/20/50 ms, and speaker-clustered uncertainty. Assess F1/F2 and duration bias on reference-aligned tokens at the original sampling rate. If comparing SPPAS, check potential training/test overlap.

```bash
# Run only after decisions are frozen; repeat for each model if comparing.
mfa align "$WORK/corpus/test" "$WORK/nigerian_pidgin.dict" "$WORK/models/nigerian_pidgin_adapted_mfa.zip" "$WORK/alignments/test_adapted" --clean --num_jobs 4
mfa model save acoustic "$WORK/models/nigerian_pidgin_adapted_mfa.zip"
mfa model save dictionary "$WORK/nigerian_pidgin.dict"
```

A future public model release requires a model card, source/rights checks, documentation of lexicon mapping, sample and speaker coverage, and independent evaluation. No trained weights or performance scores are bundled. Tested only on synthetic input, not the real corpus or an MFA installation.

## Sources
- https://github.com/UniversalDependencies/UD_Naija-NSC — corpus metadata and timestamps.
- https://montreal-forced-aligner.readthedocs.io/en/v3.3.8/user_guide/workflows/adapt_acoustic_model.html — adaptation syntax and method.
- https://montreal-forced-aligner.readthedocs.io/en/v3.3.8/user_guide/workflows/dictionary_generating.html — G2P syntax.
- https://aclanthology.org/2024.lrec-main.1068/ — NaijaSynCor-Prosody and pronunciation resource.
