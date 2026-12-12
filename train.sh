#!/usr/bin/env bash
set -euo pipefail
WORK=${1:?Usage: bash train.sh /path/to/work [jobs]}
JOBS=${2:-4}
WORK=$(cd "$WORK" && pwd)
DICT="$WORK/nigerian_pidgin.dict"
[[ -s "$DICT" ]] || { echo 'Finalize reviewed dictionary first.'; exit 1; }
for split in train dev test; do [[ -d "$WORK/corpus/$split" ]] || exit 1; done
mkdir -p "$WORK/models" "$WORK/alignments" "$WORK/logs"
mfa version | tee "$WORK/logs/mfa_version.txt"
mfa model download acoustic english_mfa
mfa validate "$WORK/corpus/train" "$DICT" --acoustic_model_path english_mfa --output_directory "$WORK/validation" --clean 2>&1 | tee "$WORK/logs/validate.log"
echo 'Inspect validation and resolve serious errors before proceeding.'
read -r -p 'Continue with training? Type YES: ' OK
[[ "$OK" == YES ]] || exit 1
mfa adapt "$WORK/corpus/train" "$DICT" english_mfa "$WORK/models/nigerian_pidgin_adapted_mfa.zip" --clean --num_jobs "$JOBS" 2>&1 | tee "$WORK/logs/adapt.log"
mfa train "$WORK/corpus/train" "$DICT" "$WORK/models/nigerian_pidgin_mfa.zip" --clean --num_jobs "$JOBS" 2>&1 | tee "$WORK/logs/train.log"
for system in baseline adapted scratch; do
  case "$system" in baseline) MODEL=english_mfa;; adapted) MODEL="$WORK/models/nigerian_pidgin_adapted_mfa.zip";; scratch) MODEL="$WORK/models/nigerian_pidgin_mfa.zip";; esac
  mfa align "$WORK/corpus/dev" "$DICT" "$MODEL" "$WORK/alignments/dev_$system" --clean --num_jobs "$JOBS" 2>&1 | tee "$WORK/logs/dev_$system.log"
done
echo 'Development alignments ready. Freeze decisions before aligning the test partition.'
