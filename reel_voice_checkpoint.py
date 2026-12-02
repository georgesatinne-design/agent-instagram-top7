"""Reuse only the exact spoken script. Legacy artifacts without audio hashes
are never trusted as recognized audio: re-run ASR. No remote or Buffer mutation."""
from pathlib import Path
import json,wave
from shutil import copy2
from difflib import SequenceMatcher
from reel_manual import need
from reel_recovery import atomic,sha
from reel_voice_language import tokens
from reel_semantic_planner import align

def verify(brief,plan,path,audit):
    from reel_film_v2 import annotated_beats,timeline
    beats=annotated_beats(plan);script=' '.join(b['text'] for b in beats);expected=tokens(script)
    with wave.open(str(path),'rb') as f:
        need(f.getsampwidth()==2 and f.getnframes()>0,'PCM invalide')
        duration=f.getnframes()/f.getframerate()
    need(abs(duration-float(audit['duration_s']))<.03,'Durée vocale modifiée')
    heard=audit['heard'];observed=tokens(' '.join(w['word'] for w in heard))
    coverage=sum(x.size for x in SequenceMatcher(None,expected,observed,autojunk=False).get_matching_blocks())/len(expected)
    need(coverage>=.90 and heard and observed[:3]==expected[:3] and heard[0]['start']<=.35,'Diction ou ouverture à corriger')
    shots,alignment=align(beats,heard,duration,1)
    need(alignment>=.90,'Alignement insuffisant');timeline(brief,shots)
    return shots,duration,{**audit,'coverage':coverage,'script':script,'voice_sha256':sha(path),'naturalness':'A_ECOUTER'}

def recover_voice(brief,plan,source,out):
    source=Path(source);out=Path(out)
    script=' '.join(b['text'] for b in plan['beats'])
    for folder in sorted(source.glob('voice_*')):
        try:
            path=folder/'voice.wav';audit=json.loads((folder/'voice_audit.json').read_text())
            if audit.get('script')!=script:continue
            if audit.get('voice_sha256')!=sha(path):continue
            shots,duration,audit=verify(brief,plan,path,audit)
            target=out/'voice_reused';target.mkdir(parents=True,exist_ok=True)
            copy2(path,target/'voice.wav');atomic(target/'voice_audit.json',audit)
            return target/'voice.wav',shots,duration,audit
        except (ValueError,OSError,KeyError,TypeError,wave.Error):continue
    return None

def exact_voice_for_revision(brief,plan,render,out):
    render=Path(render);out=Path(out);data=json.loads((render/'timeline.json').read_text())
    path=(render/data['voice_path']).resolve()
    need(path.is_relative_to(render.resolve()) and sha(path)==data['voice_sha256'],'Source vocale incompatible')
    audit=data['voice'];need(audit.get('script')==' '.join(b['text'] for b in plan['beats']),'Révision a changé le récit')
    need(audit.get('voice_sha256')==sha(path),'Prise vocale modifiée')
    shots,duration,audit=verify(brief,plan,path,audit)
    dest=out/'voice_reused';dest.mkdir(parents=True,exist_ok=True);copy2(path,dest/'voice.wav')
    atomic(dest/'voice_audit.json',audit)
    return dest/'voice.wav',shots,duration,audit
