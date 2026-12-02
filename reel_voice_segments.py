"""Bounded recovery when continuous French voice casting fails.
Retain validated phrase groups; retry only failed groups. Recognition is not
a judgement of acting or timbre. No replacement of proper names or script."""
from pathlib import Path
from difflib import SequenceMatcher
import numpy as np
from reel_manual import need
from reel_recovery import Recovery,atomic,sha
from reel_voice_language import tokens,spoken_dates

def check_words(text,heard,anchors):
    expected=tokens(text);observed=tokens(' '.join(w['word'] for w in heard))
    m=SequenceMatcher(None,expected,observed,autojunk=False)
    found={i for a,b,n in m.get_matching_blocks() for i in range(a,a+n)}
    coverage=len(found)/max(1,len(expected))
    need(coverage>=.90 and heard and observed[:min(3,len(expected))]==expected[:3],'Diction du segment insuffisante')
    for word in anchors:
        key=tokens(word)
        need(len(key)==1 and any(expected[i]==key[0] for i in found),'Ancre non reconnue : '+word)
    return coverage

def trim_edges(signal,rate):
    x=np.asarray(signal,dtype=np.float32).reshape(-1)
    need(rate>0 and len(x)>0 and np.isfinite(x).all(),'Signal invalide')
    active=np.flatnonzero(np.abs(x)>.004)
    need(len(active)>0,'Segment silencieux')
    lo=max(0,int(active[0])-round(rate*.065))
    hi=min(len(x),int(active[-1])+round(rate*.10)+1)
    return x[lo:hi]

def repair_segments(model,beats,direction,out,seed=468):
    import torch,soundfile as sf
    from reel_voice_native import recognize
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    # Pairs preserve a little conversational context; no synthetic timestamps.
    groups=[beats[i:i+2] for i in range(0,len(beats),2)]
    pieces=[];rate=None;report=[]
    for i,group in enumerate(groups):
        folder=out/f'group_{i+1}';folder.mkdir(exist_ok=True)
        text=' '.join(b['text'] for b in group)
        anchors=[e['word'] for b in group for e in b.get('visual_events',[])]
        journal=Recovery(folder)
        def take(attempt):
            torch.manual_seed(seed+attempt*41)
            # Same voice description across groups. Timbre must still be listened to.
            instruction=direction+(' Diction française nette, sans avaler les mots.' if attempt else '')
            waves,sr=model.generate_voice_design(text=spoken_dates(text),language='French',instruct=instruction,max_new_tokens=2048)
            signal=trim_edges(waves[0],sr)
            sf.write(folder/'segment.wav',signal,sr,subtype='PCM_16')
            heard=recognize(folder/'segment.wav')
            atomic(folder/'recognition_attempt.json',{'heard':heard,'text':text})
            coverage=check_words(text,heard,anchors)
            atomic(folder/'accepted.json',{'coverage':coverage,'text':text,'heard':heard,'sha256':sha(folder/'segment.wav')})
        def validate():
            import json
            a=json.loads((folder/'accepted.json').read_text())
            need(a['text']==text and a['sha256']==sha(folder/'segment.wav'),'Segment altéré')
            check_words(text,a['heard'],anchors)
        journal.run('segment',{'text':text,'direction':direction,'anchors':anchors,'seed':seed,'code':sha(Path(__file__))},['segment.wav','accepted.json'],[('initial',lambda:take(0)),('diction précise',lambda:take(1))],validate=validate)
        signal,sr=sf.read(folder/'segment.wav',dtype='float32')
        need(signal.ndim==1 and (rate is None or sr==rate),'Segments incompatibles')
        rate=sr;pieces.append(signal)
        report.append({'group':i+1,'text':text,'sha256':sha(folder/'segment.wav')})
    joined=[]
    for i,piece in enumerate(pieces):
        if i:joined.append(np.zeros(round(rate*.12),dtype=np.float32))
        joined.append(piece)
    raw=out/'raw.wav';sf.write(raw,np.concatenate(joined),rate,subtype='PCM_16')
    atomic(out/'segment_report.json',{'groups':report,'raw_sha256':sha(raw),'timbre_consistency':'A_ECOUTER','artistic_validated':False,'publication_allowed':False})
    return raw
