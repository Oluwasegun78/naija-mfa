#!/usr/bin/env python3
"""Build a provisional training lexicon; require explicit review of G2P additions."""
import argparse,csv,re,unicodedata
from collections import defaultdict
from pathlib import Path

def read_dict(p):
    d=defaultdict(set)
    if not p:return d
    for line in p.read_text(encoding='utf-8-sig').splitlines():
        cols=line.strip().split()
        if len(cols)<2 or cols[0].startswith('#'):continue
        word=unicodedata.normalize('NFC',cols.pop(0)).lower()
        while cols and re.fullmatch(r'[0-9]+(?:\.[0-9]+)?(?:[eE][-+]?\d+)?',cols[0]):cols.pop(0)
        if cols:d[word].add(tuple(cols))
    return d

def main():
    p=argparse.ArgumentParser();p.add_argument('--work',type=Path,required=True);p.add_argument('--base',type=Path,required=True);p.add_argument('--reviewed',type=Path);p.add_argument('--g2p',type=Path);p.add_argument('--finalize',action='store_true');a=p.parse_args();w=a.work
    base=read_dict(a.base); reviewed=read_dict(a.reviewed); g2p=read_dict(a.g2p)
    if not base:raise SystemExit('Empty base dictionary')
    vocab={r['word']:int(r['count']) for r in csv.DictReader((w/'vocab_train.csv').open(encoding='utf-8'))}
    oov=sorted(set(vocab)-set(base)-set(reviewed),key=lambda x:(-vocab[x],x));(w/'oov_train.txt').write_text('\n'.join(oov)+ ('\n' if oov else ''),encoding='utf-8')
    with (w/'lexicon_review.csv').open('w',encoding='utf-8',newline='') as f:
        wr=csv.writer(f);wr.writerow(['word','train_count','source','pronunciation_candidates','review_status'])
        for word,n in sorted(vocab.items(),key=lambda t:(-t[1],t[0])):
            src,d=('reviewed',reviewed) if word in reviewed else ('english_dictionary',base) if word in base else ('english_g2p_unreviewed',g2p) if word in g2p else ('missing',{})
            wr.writerow([word,n,src,' | '.join(' '.join(x) for x in sorted(d.get(word,[]))),'accepted' if src=='reviewed' else 'review_required'])
    if a.finalize:
        if oov:raise SystemExit(f'{len(oov)} training OOV types still require reviewed pronunciations. See oov_train.txt.')
        # Conservative check: use only phones observed in compatible base lexicon.
        phones={ph for variants in base.values() for pron in variants for ph in pron}; invalid={ph for variants in reviewed.values() for pron in variants for ph in pron if ph not in phones}
        if invalid:raise SystemExit('Phones absent from base dictionary (verify or map before adaptation): '+', '.join(sorted(invalid)))
        # Fixed full base lexicon + reviewed overrides; no held-out acoustic data used.
        merged=dict(base);merged.update(reviewed)
        (w/'nigerian_pidgin.dict').write_text(''.join(f'{word}\t{" ".join(pron)}\n' for word,variants in sorted(merged.items()) for pron in sorted(variants)),encoding='utf-8')
        for split in ['train','dev','test']:
            vs={r['word']:int(r['count']) for r in csv.DictReader((w/f'vocab_{split}.csv').open(encoding='utf-8'))}; missing=set(vs)-set(merged); print(split,'OOV token rate:',sum(vs[x] for x in missing)/max(1,sum(vs.values())))
        print('Wrote provisional Pidgin-adapted lexicon; review in-vocabulary English pronunciations too.')
    else:print(f'{len(vocab)} training word types; {len(oov)} OOVs. Review lexicon_review.csv.')
if __name__=='__main__':main()
