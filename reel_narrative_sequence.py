"""V5 laboratory director. Explicit annotated arc; no autonomous selection claim."""
import argparse,json
from pathlib import Path
from copy import deepcopy
from reel_manual import need
from reel_voice_language import tokens
from reel_recovery import atomic
from reel_creative_v2 import ROOT,MODEL,ask,load_briefs,contact_sheet,validate_plan
from reel_narrative_memory import validate_arc
from reel_director_staged import stage,obj,enum,STR,compact,phase,storyboard_schema,compile_shots

META=('angle','promise','payoff','recipient','emotion','share_reason','voice_direction')
REVIEW=obj({'decision':enum(['PROCEED','REVISE']),'problem':STR})

def check_text(text,previous):
    need(isinstance(text,str),'Texte invalide')
    words=tokens(text)
    need(4<=len(words)<=26,'Densité orale invalide')
    for old in previous:
        other=set(tokens(old))
        need(tuple(words)!=tuple(tokens(old)) and len(set(words)&other)/max(1,len(set(words)|other))<.8,'Phrase répétée')

def check_review(v):
    need(v['decision'] in ('PROCEED','REVISE') and (v['decision']!='PROCEED' or not v['problem'].strip()),'Verdict incohérent')

def beat_for(u,text):
    return {'role':u['role'],'text':text,'claims':list(u['claims']),'purpose':u['intent'],'emotion':u['emotion'],'reward':u['reward']}

def assemble(b,a,beats):
    plan={k:a[k] for k in META}
    plan.update(hooks=a['hooks'],beats=beats)
    return validate_plan(b,plan)

def reference_plan(b,a):
    memory=validate_arc(b,a['units'],a['reserved'])
    beats=[]
    for u in a['units']:
        check_text(u['text'],[x['text'] for x in beats])
        beat=beat_for(u,u['text']);beat['shots']=deepcopy(u['shots']);beats.append(beat)
    return assemble(b,a,beats),memory

def allowed_regions(b,u):
    return sorted({r for c in b['claims'] if c['id'] in u['claims'] for r in c['regions']})

def model_plan(b,a,images,out,judge=ask):
    memory=validate_arc(b,a['units'],a['reserved'])
    claims={c['id']:c for c in b['claims']}
    beats=[];visual_history=[]
    style=json.loads((ROOT/'reel_reference/style_calibration.json').read_text(encoding='utf8'))['principles']
    for i,(u,state) in enumerate(zip(a['units'],memory)):
        folder=out/f'unit_{i+1:02}';folder.mkdir(parents=True,exist_ok=True)
        allowed=allowed_regions(b,u);regions={r:b['regions'][r] for r in allowed}
        sheet=contact_sheet({**b,'regions':regions},images);sheet.save(folder/'proof.jpg',quality=93)
        # Future claim text and future proof regions are withheld.
        context={'subject':b['subject'],'role':u['role'],'new_claims':[claims[x] for x in state['fresh']],
          'allowed_claims':[claims[x] for x in u['claims']],'already_told':[x['text'] for x in beats],
          'questions_pending':state['before']['pending'],'questions_closed_here':u['closes'],
          'intent':u['intent'],'emotion':u['emotion'],'reward':u['reward']}
        def valid_line(v):
            need(set(v)=={'text'},'Une seule unité attendue')
            check_text(v['text'],[x['text'] for x in beats])
        objection=''
        for attempt in range(2):
            if i==0:
                text=u['text'];origin='accroche de référence'
            else:
                line=stage(folder,f'line_{attempt}',"Écris uniquement cette unité en français oral, 4 à 26 mots. Donne l'information nouvelle autorisée. Ni autre accroche, ni anticipation. Aucun fait extérieur. Le payoff résume sans nouvelle révélation.\n"+compact(context)+"\nCorrection : "+objection+"\n"+phase({17,18,19,20,21,22,120,121,122,123,124,125}),obj({'text':STR}),valid_line,judge=judge,limit=180)
                text=line['text'];origin='modèle'
            review=stage(folder,f'fact_review_{attempt}',"Relis cette seule unité contre les faits autorisés. Détecte invention, contradiction, répétition et information manquante. PROCEED avec problem vide si exacte; sinon REVISE et problème précis.\n"+compact({'phrase':text,'context':context}),REVIEW,check_review,judge=judge,limit=160)
            if review['decision']=='PROCEED':break
            objection=review['problem'];need(i!=0,'Accroche de référence contestée')
        else:raise ValueError('Unité documentaire non résolue : '+str(i+1))
        beat=beat_for(u,text)
        prompt=("Conçois cette unité en 1 à 3 plans. Évite le diaporama. Les éléments peuvent persister et évoluer. "
          "anchor=start puis mot unique prononcé; hold/push/pull/pan/rotate/compare. Rotation uniquement autorisée; pan/compare avec autre région de même archive. "
          "graphic_kind none/emphasis/second_proof/focus/scene. Pour scene : hold, other_region admissible, graphic_anchor mot unique du dévoilement, graphic_text 1–4 mots réellement dits, text_anchor dernier mot, relation none/link, entry fade/slide. Pour focus : sous-région incluse. Pour emphasis : mots réellement prononcés. Pour second_proof : compare. Si absent, none. sound_anchor start ou mot unique.\n"
          +compact({'beat':beat,'regions':regions,'previous_visual':visual_history[-1:]})+"\n"+compact(style))
        decision=stage(folder,'visual',prompt,storyboard_schema(allowed),lambda v:compile_shots(v,beat,b),images=[sheet],judge=judge,limit=520)
        beat['shots']=compile_shots(decision,beat,b)
        visual_history.append({'unit':i+1,'regions':[s['region'] for s in beat['shots']],'end':beat['shots'][-1]})
        beats.append(beat)
        atomic(folder/'decision.json',{'state':state,'beat':beat,'text_origin':origin,'review':review})
        atomic(out/'narrative_memory.json',{'completed':i+1,'states':memory[:i+1],'spoken':[x['text'] for x in beats],'visual_history':visual_history,'publication_allowed':False})
    plan=assemble(b,a,beats)
    review=stage(out,'story_review',"Relis le récit entier contre les faits. Contrôle progression, curiosité, moment de la chute et lien image/texte. PROCEED avec problem vide uniquement sans défaut substantiel; sinon REVISE. Aucune mesure d'audience.\n"+compact({'claims':b['claims'],'beats':beats}),REVIEW,check_review,judge=judge,limit=350)
    need(review['decision']=='PROCEED','Récit global à reprendre : '+review['problem'])
    return plan,memory,review

def main():
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--subject',required=True);p.add_argument('--reference',action='store_true');x=p.parse_args()
    b,images=next((b,i) for b,i in load_briefs() if b['fact_id']==x.subject)
    a=json.loads((ROOT/'reel_reference/narrative_arc_krazykat.json').read_text(encoding='utf8'))
    need(a['fact_id']==b['fact_id'],'Arc documentaire absent')
    x.out.mkdir(parents=True,exist_ok=True)
    if x.reference:
        plan,memory=reference_plan(b,a);review={'decision':'REFERENCE_A_EVALUER'}
        atomic(x.out/'narrative_memory.json',{'states':memory,'spoken':[u['text'] for u in plan['beats']],'publication_allowed':False})
    else:plan,memory,review=model_plan(b,a,images,x.out)
    atomic(x.out/'director_plan.json',{'brief':b,'plan':plan,'director':'sequential_v5','origin':'reference_editoriale' if x.reference else 'modele_sequentiel','model':None if x.reference else MODEL,'critique':review,'artistic_validated':False,'publication_allowed':False})
if __name__=='__main__':main()
