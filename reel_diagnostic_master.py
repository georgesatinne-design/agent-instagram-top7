"""Render a rejected but complete voice take for private inspection only.
This command never calls the production chain or marks the voice as accepted.
It preserves the exact failed voice, the script and the original source images.
"""
import argparse,json
from pathlib import Path
from copy import deepcopy
from shutil import copy2
from reel_creative_v2 import load_briefs,validate_plan
from reel_film_v2 import annotated_beats,timeline,render_film
from reel_semantic_planner import align
from reel_voice_language import tokens
from reel_recovery import atomic,sha
from reel_manual import need
from difflib import SequenceMatcher
import wave

def prepare(data,audit,source):
    plan=data['plan'];brief=data['brief'];expected=' '.join(b['text'] for b in plan['beats'])
    need(audit['script']==expected and sha(source)==audit['voice_sha256'],'Source vocale incompatible')
    observed=tokens(' '.join(w['word'] for w in audit['heard']))
    words=tokens(expected)
    coverage=sum(x.size for x in SequenceMatcher(None,words,observed,autojunk=False).get_matching_blocks())/len(words)
    need(.82<=coverage<.90 and observed[:3]==words[:3],'Prise hors périmètre diagnostic')
    # The rejected take pronounced a form recognized as "perchée"; use
    # a later actually recognized word, not a fictional timing.
    changes=[]
    for b in plan['beats']:
        for s in b['shots']:
            g=s.get('graphic')
            if b['role']=='reveal' and g and g.get('anchor')=='perché' and s.get('sound_anchor')=='perché':
                need(tokens(b['text']).count('haut')==1,'Ancre de remplacement ambiguë')
                g['anchor']='haut';s['sound_anchor']='haut'
                changes.append({'beat':'reveal','before':'perché','after':'haut','reason':'ancre alternative reconnue, sans modifier la parole'})
    validate_plan(brief,plan)
    with wave.open(str(source),'rb') as f:duration=f.getnframes()/f.getframerate()
    need(abs(duration-audit['duration_s'])<.03,'Durée incompatible')
    shots,alignment=align(annotated_beats(plan),audit['heard'],duration,1)
    timeline(brief,shots)
    return shots,duration,coverage,alignment,changes

def main():
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--out',type=Path,required=True);x=p.parse_args()
    prior=x.source;out=x.out;out.mkdir(parents=True,exist_ok=True)
    data=json.loads((prior/'plan/director_plan.json').read_text())
    brief,images=next((b,i) for b,i in load_briefs() if b['fact_id']==data['brief']['fact_id'])
    need(brief==data['brief'] and data['origin']=='reference_editoriale','Dossier non identique')
    src=prior/'render/voice_2/voice.wav';audit=json.loads((src.parent/'voice_audit.json').read_text())
    data=deepcopy(data);shots,duration,coverage,alignment,changes=prepare(data,audit,src)
    voice=out/'voice_rejected.wav';copy2(src,voice)
    data.update(origin='diagnostic_reference_editoriale',publication_allowed=False,artistic_validated=False)
    report={'voice_gate':'REFUSE','coverage':coverage,'alignment':alignment,'required_coverage':.90,'changes':changes,'source_sha256':sha(voice),'publication_allowed':False,'artistic_validated':False,'script_origin':'reference_editoriale'}
    atomic(out/'diagnostic_report.json',report);atomic(out/'director_plan.json',data)
    render_film(data,images,voice,shots,duration,{**audit,'voice_gate':'REFUSE'},out)
    (out/'reel_a_evaluer.mp4').replace(out/'KrazyKat_DIAGNOSTIC_NON_VALIDÉ.mp4')
if __name__=='__main__':main()
