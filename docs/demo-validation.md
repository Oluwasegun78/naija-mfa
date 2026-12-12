# Local demonstration and structural validation

Tested environment: MFA 3.3.8 on macOS, with the adapted model and provisional dictionary already present locally. The example below assumes the original development workspace exists. Other users must supply their own audio/transcript pairs and obtain authorized model assets; these are not bundled.

```bash
conda activate aligner
WORK="$HOME/Documents/UD_Naija-NSC/Naija_MFA_v01"
python3 - "$WORK" <<'PY'
from pathlib import Path
import shutil, sys
work = Path(sys.argv[1])
source = work / "corpus/dev"
target = work / "Demo_Corpus"
if target.exists():
    raise SystemExit("Demo_Corpus already exists; use a fresh directory or inspect existing files.")
pairs = [p for p in sorted(source.rglob("*.wav")) if p.with_suffix(".lab").is_file()][:5]
if len(pairs) != 5:
    raise SystemExit("Expected five WAV/LAB pairs.")
for wav in pairs:
    dest = target / wav.parent.name
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copy2(wav, dest / wav.name)
    shutil.copy2(wav.with_suffix(".lab"), dest / wav.with_suffix(".lab").name)
print("Copied", len(pairs), "pairs")
PY
mfa align "$WORK/Demo_Corpus" "$WORK/nigerian_pidgin_provisional.dict" \
  "$WORK/models/nigerian_pidgin_adapted_mfa.zip" "$WORK/Demo_Aligned" \
  --clean --num_jobs 4
```

Use a fresh output directory for new tests to avoid counting stale exports. Run the following structural check with Praatio installed in the environment.

```bash
python3 - "$WORK" <<'PY'
from pathlib import Path
from praatio import textgrid
import sys
work = Path(sys.argv[1])
source = work / "Demo_Corpus"
output = work / "Demo_Aligned"
expected = {p.relative_to(source).with_suffix(".TextGrid") for p in source.rglob("*.wav")}
actual = {p.relative_to(output) for p in output.rglob("*.TextGrid")}
assert len(expected) == 5 and actual == expected, "Missing or unexpected TextGrids"
passed = 0
for rel in sorted(expected):
    tg = textgrid.openTextgrid(str(output / rel), includeEmptyIntervals=False)
    counts = {"words": 0, "phones": 0}
    for name in tg.tierNames:
        for kind in counts:
            if kind[:-1] in name.lower():
                counts[kind] += sum(bool(e.label.strip()) and e.end > e.start
                                    for e in tg.getTier(name).entries)
    ok = all(counts.values())
    passed += int(ok)
    print(rel, counts, "PASS" if ok else "FAIL")
print(f"Passed {passed}/{len(expected)}")
assert passed == len(expected)
PY
```

The original local test exported five TextGrids and passed five of five structural checks. The stricter path-matching check above is a documented extension, not a separately executed test. See [reported results](../results/smoke_test_results.csv).

This test establishes file export and parseability, not phonetic boundary accuracy or generalization to unseen external recordings. Do not redistribute the demonstration audio or model assets until permissions have been established.
