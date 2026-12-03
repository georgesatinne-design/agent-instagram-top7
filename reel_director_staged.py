"""Specialised, resumable director replacing the failed monolithic prompt.
A schema constrains structure, not truth. Small requests isolate creative errors;
no unverified fallback story and no publication. The manual's sections are routed
to their applicable decision, not treated as a single magic prompt.
"""
import argparse,json,re
from pathlib import Path
from copy import deepcopy
from reel_creative_v2 import ROOT,MODEL,ask,load_briefs,contact_sheet,validate_plan
from reel_recovery import Recovery,atomic,sha
from reel_voice_language import tokens
from reel_manual import need
from reel_information_graphics import validate_graphic

def obj(props):
    return {'type':'object','properties':props,'required':list(props),'additionalProperties':False}
def arr(item,low,high):
    return {'type':'array','items':item,'minItems':low,'maxItems':high}
def enum(values):return {'type':'string','enum':list(values)}
STR={'type':'string'}
def compact(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'))
def section_rows():
    rows=json.loads((ROOT/'reel_reference/manual_sections.json').read_text())['sections']
    need({r['id'] for r in rows}==set(range(1,161)) and len(rows)==160,'Manuel incomplet')
    return rows
def phase(ids):
    return '\n'.join(f"{r['id']} : {r['requirement']}" for r in section_rows() if r['id'] in ids)
def stage(out,name,prompt,schema,validate,*,images=(),judge=ask,limit=900):
    out.mkdir(parents=True,exist_ok=True)
    file=out/(name+'.json');journal=Recovery(out)
    # Include the bytes of visual inputs and relevant code in the cache identity.
    import hashlib
    ids=[{'size':im.size,'mode':im.mode,'sha256':hashlib.sha256(im.tobytes()).hexdigest()} for im in images]
    key={'model':getattr(judge,'model_id',MODEL),'prompt':prompt,'schema':schema,'images':ids,'code':sha(Path(__file__)),'max_tokens':limit,'retry_max_tokens':min(limit+max(256,limit//2),6000)}
    def generate(i):
        prior=out/(name+'.rejected.json')
        detail=prior.read_text()[-1500:] if i and prior.is_file() else ''
        previous=out/f'{name}.attempt_{i}.json'
        if i and previous.is_file():detail+='\nRéponse précédente (corriger, ne pas répéter) : '+previous.read_text()[-3500:]
        try:
            candidate=judge(prompt+('\nCorrige uniquement ces défauts : '+detail if detail else ''),list(images),schema=schema,max_tokens=limit if not i else min(limit+max(256,limit//2),6000),temperature=.4 if not i else .68)
            atomic(out/f'{name}.attempt_{i+1}.json',candidate)
            validate(candidate)
            atomic(file,candidate)
        except (ValueError,TypeError,KeyError,IndexError,AttributeError) as e:
            atomic(prior,{'error':str(e)})
            raise ValueError(str(e)) from e
    journal.run(name,key,[file.name],[('initial',lambda:generate(0)),('correction ciblée',lambda:generate(1))],validate=lambda:validate(json.loads(file.read_text())))
    return json.loads(file.read_text())

def hook_validator(value,claims):
    hooks=value['hooks'];need(len(hooks)==5,'Cinq accroches nécessaires')
    need(len({h['mechanism'] for h in hooks})==5,'Mécanismes non diversifiés')
    seen=set()
    for h in hooks:
        words=tokens(h['text']);key=tuple(words)
        need(4<=len(words)<=17 and key not in seen,'Accroche répétée ou trop longue');seen.add(key)
        need(bool(h['claims']) and set(h['claims'])<=claims,'Accroche sans preuve')
        need(h['why'].strip(),'Intention absente')

def script_validator(value,hooks,b):
    beats=value['beats'];ids={c['id'] for c in b['claims']}
    need(4<=len(beats)<=8 and beats[0]['role']=='hook' and beats[-1]['role']=='payoff','Structure invalide')
    h=next((h for h in hooks if h['text']==beats[0]['text']),None)
    need(h is not None and set(h['claims'])<=set(beats[0]['claims']),'Accroche modifiée ou preuve perdue')
    seen=set();facts=set();total=0
    for beat in beats:
        words=tokens(beat['text']);key=tuple(words)
        need(1<=len(words)<=30 and key not in seen,'Phrase répétée ou trop dense');seen.add(key)
        need(set(beat['claims'])<=ids and beat['claims'],'Fait non documenté')
        need(all(beat[k].strip() for k in ('purpose','emotion','reward')),'Unité sans intention')
        facts.update(beat['claims']);total+=len(words)
    need(set(b['required_claims'])<=facts and 32<=total<=145,'Récit incomplet ou durée inadaptée')
    need(any(x['role']=='reveal' for x in beats[1:-1]),'Révélation absente')
    for k in ('angle','promise','payoff','recipient','emotion','share_reason','voice_direction'):need(value[k].strip(),'Champ vide '+k)

def compile_shots(raw,beat,b):
    claims={c['id']:c for c in b['claims']}
    allowed={r for cid in beat['claims'] for r in claims[cid]['regions']}
    words=tokens(beat['text']);shots=[]
    for item in raw['shots']:
        s={k:item[k] for k in ('anchor','region','move','why','sound')}
        need(s['region'] in allowed and s['why'].strip(),'Plan non documenté')
        if s['move'] in ('pan','compare'):
            other=item['other_region'];need(other in allowed and other!=s['region'] and b['regions'][other]['asset']==b['regions'][s['region']]['asset'],'Comparaison non justifiée')
            s['other_region']=other
        if s['move']=='rotate':need(b['regions'][s['region']].get('rotatable') is True,'Rotation interdite')
        kind=item['graphic_kind']
        if kind!='none':
            g={'kind':kind,'anchor':item['graphic_anchor'],'why':item['why']}
            if kind=='emphasis':g['text']=item['graphic_text']
            if kind in ('focus','scene'):g['target_region']=item['other_region']
            if kind=='scene':g.update(text=item['graphic_text'],text_anchor=item['text_anchor'],relation=item['relation'],entry=item['entry'])
            s['graphic']=g
        if item['sound_anchor']!='start':
            s['sound_anchor']=item['sound_anchor']
            need(s['sound']!='none','Ancre sans son')
        shots.append(s)
    need(1<=len(shots)<=3 and shots[0]['anchor']=='start','Découpage incomplet')
    positions=[0]
    for s in shots[1:]:
        key=tokens(s['anchor']);need(len(key)==1 and words.count(key[0])==1,'Ancre ambiguë')
        positions.append(words.index(key[0]))
    need(all(a<z for a,z in zip(positions,positions[1:])),'Ordre des plans invalide')
    positions.append(len(words))
    for i,s in enumerate(shots):
        validate_graphic(s,words,positions[i],positions[i+1],b['regions'],allowed)
        if s.get('sound_anchor','start')!='start':
            key=tokens(s['sound_anchor']);need(len(key)==1 and words.count(key[0])==1 and positions[i]<=words.index(key[0])<positions[i+1],'Ancre sonore invalide')
    return shots

def storyboard_schema(allowed):
    return obj({'shots':arr(obj({'anchor':STR,'region':enum(allowed),'move':enum(['hold','push','pull','pan','rotate','compare']),
        'other_region':enum(['none']+allowed),'why':STR,'sound':enum(['none','page_turn','soft_impact','reveal_tick']),
        'sound_anchor':STR,'graphic_kind':enum(['none','emphasis','second_proof','focus','scene']),'graphic_anchor':STR,'graphic_text':STR,
        'text_anchor':STR,'relation':enum(['none','link']),'entry':enum(['fade','slide'])}),1,3)})

def make_plan(b,images,out,judge=ask):
    out.mkdir(parents=True,exist_ok=True);sheet=contact_sheet(b,images);sheet.save(out/'archives_annotees.jpg',quality=93)
    claims={c['id']:c for c in b['claims']}
    context=compact({'subject':b['subject'],'claims':b['claims'],'required_claims':b['required_claims']})
    calibration=json.loads((ROOT/'reel_reference/style_calibration.json').read_text())
    visual_style=compact(calibration['principles'])
    # Do not let the earlier inaccurate VLM transcription override verified claims.
    hook_schema=obj({'hooks':arr(obj({'text':STR,'claims':arr(enum(claims),1,3),'mechanism':enum(['paradoxe','question','action','contraste','preuve']),'why':STR}),5,5)})
    hooks=stage(out,'hooks',"Écris cinq accroches françaises courtes, distinctes, factuellement exactes, chacune avec un mécanisme différent parmi paradoxe/question/action/contraste/preuve. Une seule question claire, pas de date scolaire. Ne révèle pas tout. Ne complète aucun détail.\n"+context+"\n"+phase(set(range(1,11))|set(range(120,126))),hook_schema,lambda v:hook_validator(v,set(claims)),judge=judge,limit=650)['hooks']
    script_schema=obj({**{k:STR for k in ('angle','promise','payoff','recipient','emotion','share_reason','voice_direction')},'beats':arr(obj({'role':enum(['hook','context','action','conflict','rehook','reveal','payoff']),'text':STR,'claims':arr(enum(claims),1,3),'purpose':STR,'emotion':STR,'reward':STR}),4,8)})
    review_schema=obj({'decision':enum(['PROCEED','REVISE']),'defects':arr(STR,0,5),'revision':STR})
    def review_valid(v):
        need(v['decision'] in ('PROCEED','REVISE') and isinstance(v['defects'],list) and (v['decision']!='PROCEED' or not v['defects']),'Verdict incohérent')
    feedback=''
    for attempt in range(2):
        folder=out/f'story_{attempt+1}'
        script=stage(folder,'script',"Écris un récit oral captivant, 60 à 100 mots environ. Choisis et recopie exactement une accroche. Chaque unité apporte une information différente. Évite de répéter la promesse et de donner des motivations absentes des faits. Utilise seulement les faits documentés. La chute doit expliquer une vraie découverte. La direction vocale décrit une interprétation française, pas une fiche.\n"+context+"\nAccroches:"+compact(hooks)+"\n"+phase(set(range(14,24))|set(range(114,120))|set(range(126,138)))+"\nCorrections antérieures : "+feedback,script_schema,lambda v:script_validator(v,hooks,b),judge=judge,limit=1100)
        critique=stage(folder,'narrative_review',"Tu es le relecteur documentaire. Compare chacune des phrases aux faits, détecte les inventions, répétitions, promesses non tenues, formulation scolaire, absence de progression. PROCEED uniquement si aucune objection substantielle; sinon REVISE et corrections concrètes. Ne juge pas une audience réelle.\n"+context+"\n"+compact(script),review_schema,review_valid,judge=judge,limit=400)
        if critique['decision']=='PROCEED':break
        feedback=compact(critique)
    else:raise ValueError('Récit non admissible après relecture')
    plan={**script,'hooks':[h['text'] for h in hooks]}
    for i,beat in enumerate(plan['beats']):
        allowed=sorted({r for cid in beat['claims'] for r in claims[cid]['regions']})
        regions={r:b['regions'][r] for r in allowed}
        # Only the relevant original regions enter this visual decision.
        sub={**b,'regions':regions};visual=contact_sheet(sub,images)
        visual.save(folder/f'proof_{i+1}.jpg',quality=92)
        request=("Tu réalises uniquement cette unité. Choisis 1 à 3 plans et leur intention; ancre start puis un mot unique réellement prononcé. "
        "Un dessin peut rester visible pendant que des éléments apparaissent. Préfère une scène évolutive à un zoom gratuit. "
        "move hold/push/pull/pan/rotate/compare; rotate seulement si rotatable. other_region pour pan/compare/focus/scene, sinon none. "
        "graphic_kind none/emphasis/second_proof/focus/scene. Pour scene : hold, seconde région documentée, graphic_anchor mot unique du dévoilement, graphic_text 1–4 mots réellement dits, text_anchor dernier mot de ce texte unique, relation none/link (même archive), entry fade/slide. Pour focus : sous-région incluse. Pour emphasis : texte réellement dit. Pour second_proof : compare. "
        "Quand graphisme absent, mets none dans ses textes et ancres. sound_anchor start ou mot unique si bruitage motivé. Aucun contenu inventé.\n"
        +compact(beat)+"\nRégions:"+compact(regions)+"\n"+visual_style+"\n"+phase(set(range(24,29))|set(range(38,57))|set(range(138,146))))
        data=stage(folder,f'shot_{i+1}',request,storyboard_schema(allowed),lambda v:compile_shots(v,beat,b),images=[visual],judge=judge,limit=580)
        beat['shots']=compile_shots(data,beat,b)
    plan=validate_plan(b,plan)
    result={'brief':b,'plan':plan,'model':MODEL,'director':'staged_v3','manual_sections_loaded':160,'manual_applied':'Sections routées par tâche, assimilation non certifiée','critique':critique,'artistic_validated':False,'publication_allowed':False,'source_limits':'Lien aux preuves contrôlé; relecture humaine nécessaire.'}
    atomic(out/'director_plan.json',result)
    return result

def main():
    a=argparse.ArgumentParser();a.add_argument('--out',type=Path,required=True);a.add_argument('--subject',required=True);x=a.parse_args()
    for b,images in load_briefs():
        if b['fact_id']==x.subject:
            x.out.mkdir(parents=True,exist_ok=True)
            atomic(x.out/'subject_selection.json',{'selected':x.subject,'basis':'reprise explicite du sujet choisi par le run 46782408684, sans reprendre ses textes défectueux'})
            make_plan(b,images,x.out);return
    raise ValueError('Sujet absent ou rejeté')
if __name__=='__main__':main()
