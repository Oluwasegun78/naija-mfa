#!/usr/bin/env python3
"""Prepare utterance audio using NaijaSynCor UD timestamps; preserve provenance."""
import argparse, csv, hashlib, random, re, subprocess, unicodedata
from collections import defaultdict, Counter
from pathlib import Path
from urllib.parse import urlparse, unquote

def clean(s):
    s=unicodedata.normalize('NFC',s).lower().replace('’',"'")
    # Preserve internal apostrophes and hyphens; separate other punctuation.
    return ' '.join(re.findall(r"[^\W_]+(?:['-][^\W_]+)*",s,flags=re.UNICODE))

def blocks(p):
    meta={}; rows=[]
    for line in p.read_text(encoding='utf-8-sig').splitlines()+['']:
        if not line.strip():
            if meta or rows: yield meta,rows
            meta={}; rows=[]
        elif line.startswith('# ') and ' = ' in line:
            k,v=line[2:].split(' = ',1); meta[k]=v
        elif not line.startswith('#'):
            rows.append(line.split('\t'))

def times(rows):
    pairs=[]
    for row in rows:
        if len(row)!=10 or not row[0].isdigit() or row[3]=='PUNCT': continue
        b=re.search(r'(?:^|\|)(?:WordAlignmentBegin|AlignBegin)=(\d+)(?:\||$)',row[9]); e=re.search(r'(?:^|\|)(?:WordAlignmentEnd|AlignEnd)=(\d+)(?:\||$)',row[9])
        if b and e and int(e[1])>int(b[1]): pairs.append((int(b[1]),int(e[1])))
    return (min(x[0] for x in pairs),max(x[1] for x in pairs)) if pairs else (None,None)

def write_csv(p,rows,fields):
    with p.open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore'); w.writeheader(); w.writerows(rows)

def slug(s): return re.sub(r'[^A-Za-z0-9_-]','_',s)[:70]+'_'+hashlib.sha1(s.encode()).hexdigest()[:10]

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--root',type=Path,required=True); ap.add_argument('--out',type=Path,required=True); ap.add_argument('--seed',type=int,default=42); ap.add_argument('--max-seconds',type=float,default=30); ap.add_argument('--min-seconds',type=float,default=.3); a=ap.parse_args()
    root=a.root.expanduser().resolve(); out=a.out.expanduser().resolve(); out.mkdir(parents=True,exist_ok=True)
    if (out/'corpus').exists(): raise SystemExit('Output corpus already exists; use a new --out path to avoid stale files.')
    files=sorted(root.glob('*.conllu')); wavs=defaultdict(list)
    for p in (root/'Audio_WAV').rglob('*.wav'): wavs[p.stem.casefold()].append(p)
    if not files or not wavs: raise SystemExit('Need *.conllu at root and WAV files in Audio_WAV/.')
    recs=[]; rejected=[]; seen=set(); durations={}
    for p in files:
        for m,rows in blocks(p):
            sid=m.get('sent_id',''); url=m.get('sound_url',''); speaker=m.get('speaker_id','').strip(); orig=m.get('text_orthographic') or m.get('text_ortho') or ''; text=clean(orig); b,e=times(rows)
            stem=Path(unquote(urlparse(url).path)).stem; paths=wavs.get(stem.casefold(),[])
            r=dict(sent_id=sid,source_url=url,speaker=speaker,recording=stem,original_text=orig,text=text,start_ms=b,end_ms=e,source_file=p.name)
            reason=None
            if not sid or not url or not text: reason='missing_id_url_or_orthography'
            elif (url,sid) in seen: reason='duplicate'
            elif not speaker or speaker.lower() in {'_','unknown','none','na','nan','?'}: reason='missing_speaker'
            elif len(paths)!=1: reason='missing_or_ambiguous_wav'
            elif b is None or (e-b)/1000<a.min_seconds or (e-b)/1000>a.max_seconds: reason='missing_or_out_of_range_duration'
            else:
                path=paths[0]; r['wav']=str(path)
                if path not in durations:
                    try: durations[path]=float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','default=noprint_wrappers=1:nokey=1',str(path)],text=True).strip())
                    except (subprocess.CalledProcessError,ValueError): durations[path]=0
                if e/1000>durations[path]+.02: reason='timestamp_exceeds_audio'
            if reason: rejected.append(dict(r,reason=reason)); continue
            seen.add((url,sid)); recs.append(r)
    # Reject overlapping utterances from different speakers (single channel cannot isolate them).
    byrec=defaultdict(list)
    for r in recs: byrec[r['wav']].append(r)
    bad=set()
    for rs in byrec.values():
        active=[]
        for r in sorted(rs,key=lambda x:x['start_ms']):
            active=[q for q in active if q['end_ms']>r['start_ms']]
            for q in active:
                if q['speaker']!=r['speaker']:
                    bad.update([(q['source_url'],q['sent_id']),(r['source_url'],r['sent_id'])])
            active.append(r)
    kept=[]
    for r in recs:
        if (r['source_url'],r['sent_id']) in bad: rejected.append(dict(r,reason='overlapping_speakers'))
        else: kept.append(r)
    # Connected components of speaker and recording: no shared recording or speaker across splits.
    parent={}
    def find(x):
        parent.setdefault(x,x)
        if parent[x]!=x: parent[x]=find(parent[x])
        return parent[x]
    def union(x,y): parent[find(x)]=find(y)
    for r in kept: union('s:'+r['speaker'],'r:'+r['wav'])
    groups=defaultdict(list)
    for r in kept: groups[find('s:'+r['speaker'])].append(r)
    fields=['sent_id','source_url','speaker','recording','original_text','text','start_ms','end_ms','source_file','wav','reason']
    write_csv(out/'rejected.csv',rejected,fields)
    if len(groups)<3: raise SystemExit(f'Only {len(groups)} independent speaker-recording groups. Need >=3; see rejected.csv.')
    # Seeded greedy duration-based partition; target proportions are approximate.
    rng=random.Random(a.seed); gs=list(groups.values()); rng.shuffle(gs)
    weight=lambda rs:sum(r['end_ms']-r['start_ms'] for r in rs)
    gs.sort(key=weight,reverse=True); total=sum(map(weight,gs)); fractions={'train':.70,'dev':.15,'test':.15}; loads=dict.fromkeys(fractions,0); counts=Counter(); done=[]
    for i,rs in enumerate(gs):
        empty=[s for s in fractions if counts[s]==0]; choices=empty if len(gs)-i==len(empty) else list(fractions)
        split=max(choices,key=lambda s:fractions[s]*total-loads[s]); loads[split]+=weight(rs); counts[split]+=1
        for r in rs:
            folder=out/'corpus'/split/slug(r['speaker']); folder.mkdir(parents=True,exist_ok=True)
            name=slug(r['recording']+'_'+r['sent_id']); clip=folder/(name+'.wav'); lab=folder/(name+'.lab')
            try:
                subprocess.run(['ffmpeg','-nostdin','-v','error','-y','-i',r['wav'],'-ss',str(r['start_ms']/1000),'-t',str((r['end_ms']-r['start_ms'])/1000),'-ac','1','-ar','16000','-c:a','pcm_s16le',str(clip)],check=True)
            except subprocess.CalledProcessError:
                clip.unlink(missing_ok=True); rejected.append(dict(r,reason='ffmpeg_failed')); continue
            lab.write_text(r['text']+'\n',encoding='utf-8'); done.append(dict(r,split=split,clip=str(clip),lab=str(lab)))
    write_csv(out/'manifest.csv',done,fields+['split','clip','lab']); write_csv(out/'rejected.csv',rejected,fields)
    for split in fractions:
        subset=[r for r in done if r['split']==split]; vocab=Counter(w for r in subset for w in r['text'].split()); write_csv(out/f'vocab_{split}.csv',[{'word':w,'count':n} for w,n in vocab.most_common()],['word','count']); print(split,len(subset),'utterances',len({r['speaker'] for r in subset}),'speakers',round(weight(subset)/3600000,3),'hours')
        if not subset: raise SystemExit('Empty split after audio extraction; inspect logs.')
    print('Rejected:',len(rejected),'See manifest.csv and rejected.csv. Verify random audio/text pairs before training.')
if __name__=='__main__': main()
