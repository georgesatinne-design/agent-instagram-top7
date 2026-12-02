"""Compact editorial contracts for the local small model.
Roles are structural keys, not model-generated repetitive array entries.
No prewritten subject or fact, no unverified fallback, no publication.
"""
import re
from reel_director_staged import stage,obj,arr,enum,STR,compact,phase
from reel_voice_language import tokens
from reel_recovery import atomic
MECHANISMS=('contradiction','secret_documente','transformation','rivalite','innovation','consequence','demonstration')
STRUCTURES={'direct':('context','action','reveal','payoff'),
            'progressive':('context','action','obstacle','reveal','payoff'),
            'comparison':('context','action','proof','reveal','payoff')}
def need(ok,msg):
    if not ok:raise ValueError(msg)
def unique_anchor(text):
    words=tokens(text)
    candidates=[w for w in words if len(w)>=4 and words.count(w)==1]
    need(candidates,'Aucun mot unique ancrable')
    return candidates[len(candidates)//2]
def overlap(a,b):
    a=set(tokens(a));b=set(tokens(b))
    return len(a&b)/max(1,len(a|b))
def angle_candidate(x,ids,archives):
    need(x['mechanism'] in MECHANISMS and 4<=len(tokens(x['hook']))<=24,'Accroche invalide')
    need(3<=len(tokens(x['payoff']))<=28 and 2<=len(tokens(x['visual_proof']))<=20,'Angle trop vague ou trop long')
    need(bool(x['evidence_ids']) and set(x['evidence_ids'])<=ids and bool(set(x['evidence_ids'])&archives) and bool(set(x['evidence_ids'])&(ids-archives)),'Accroche sans source textuelle et archive')
    need(not re.search(r"99\s*%|attendez la fin|personne ne connaît|vous n.allez jamais croire",x['hook'],re.I),'Clickbait artificiel')
def tournament(out,base,ids,archives,judge):
    angles=[];mechanisms=list(MECHANISMS)
    for group,count in enumerate((3,2),1):
        keys=['option_'+str(len(angles)+i+1) for i in range(count)]
        shape=obj({'mechanism':enum(mechanisms),'hook':STR,'payoff':STR,'visual_proof':STR,'evidence_ids':arr(enum(sorted(ids)),2,min(4,len(ids)))})
        schema=obj({key:shape for key in keys})
        def validate(v):
            current=[v[k] for k in keys]
            for x in current:angle_candidate(x,ids,archives)
            together=angles+current
            need(len({x['mechanism'] for x in together})==len(together),'Mécanismes répétés')
            need(all(overlap(a['hook'],b['hook'])<.8 for i,a in enumerate(together) for b in together[i+1:]),'Accroches trop proches')
        prompt=base+'\n'+phase([5,124,132,133])+'\nPropose '+str(count)+' angles réellement différents, avec un fait précis, une réponse vérifiable et une action visuelle concrète. Ne confonds pas le sujet avec ce que représente une archive de contexte. Hook oral 4–24 mots; payoff 3–28 mots; preuve visuelle 2–20 mots. Ne dissimule pas une absence de preuve par un mystère inventé. Options précédentes : '+compact([{'hook':x['hook'],'mechanism':x['mechanism']} for x in angles])
        try:
            result=stage(out,'compact_angles_'+str(group),prompt,schema,validate,judge=judge,limit=1000 if count==3 else 750)
            angles.extend(result[k] for k in keys)
        except (ValueError,RuntimeError,OSError) as exc:
            atomic(out/('angle_group_'+str(group)+'_repair.json'),{'error':str(exc)[:800],'strategy':'one_option_per_request'})
            for key in keys:
                available=[z for z in mechanisms if z not in {x['mechanism'] for x in angles}]
                one=obj({'mechanism':enum(available),'hook':STR,'payoff':STR,'visual_proof':STR,'evidence_ids':arr(enum(sorted(ids)),2,min(4,len(ids)))})
                def check(x):
                    angle_candidate(x,ids,archives)
                    need(x['mechanism'] in available and all(overlap(x['hook'],a['hook'])<.8 for a in angles),'Angle déjà proposé')
                x=stage(out,'single_'+key,base+'\nPropose UN seul angle documenté. 4–24 mots pour le hook; payoff 3–28 mots; preuve visuelle 2–20 mots. Cite un P et un A. Ne répète pas ces angles : '+compact(angles),one,check,judge=judge,limit=420)
                angles.append(x)
        mechanisms=[m for m in mechanisms if m not in {x['mechanism'] for x in angles}]
    schema=obj({'selected':{'type':'integer','minimum':-1,'maximum':4},'structure':enum(STRUCTURES),'why':STR})
    def choice_check(v):
        need(type(v['selected']) is int and -1<=v['selected']<5 and v['structure'] in STRUCTURES and v['why'].strip(),'Sélection invalide')
    choice=stage(out,'compact_choice',base+'\nÉlimine les accroches non étayées, répétitives, scolaires, les fausses causalités, les intrigues sans découverte concrète. Si aucune proposition ne mérite un film, selected=-1. Choisis ensuite une structure adaptée : direct, progressive, comparison. '+compact(angles),schema,choice_check,judge=judge,limit=300)
    result={'angles':angles,'selected':choice['selected'],'selection_reason':choice['why'],'structure':choice['structure']}
    atomic(out/'angles.json',result)
    need(choice['selected']>=0,'Aucun angle documentaire suffisamment solide')
    return result
def assemble(value,angle,structure,ids,archives,partial=False):
    roles=('hook',)+STRUCTURES[structure]
    if partial:roles=tuple(r for r in roles if r in value)
    beats=[];total=0
    for role in roles:
        x=value[role]
        text=angle['hook'] if role=='hook' else x['text']
        words=tokens(text);total+=len(words)
        need(4<=len(words)<=30,'Unité trop courte ou dense : '+role)
        evidence=x['evidence_ids'];visual=x['archives']
        need(bool(visual) and set(visual)<=archives and set(visual)<=set(evidence)<=ids and bool(set(evidence)&(ids-archives)),'Source documentaire ou archive absente : '+role)
        need(2<=len(tokens(x['reward']))<=18 and 2<=len(tokens(x['visual_claim']))<=20,'Fonction visuelle ou découverte insuffisante : '+role)
        need(all(overlap(text,b['text'])<.8 for b in beats),'Répétition narrative : '+role)
        need(all(overlap(x['reward'],b['reward'])<.85 for b in beats),'Récompense répétée : '+role)
        beats.append({'role':role,'text':text,'evidence_ids':evidence,'archives':visual,'reward':x['reward'],'visual_claim':x['visual_claim'],'spoken_anchor':unique_anchor(text)})
    if not partial:need(65<=total<=145,'Durée orale non conforme')
    return {'beats':beats,'ending':beats[-1]['text'] if beats else ''}
def write(out,base,angle,structure,ids,archives,judge,feedback=None):
    item={'evidence_ids':arr(enum(sorted(ids)),2,min(4,len(ids))),'archives':arr(enum(sorted(archives)),1,min(2,len(archives))),'reward':STR,'visual_claim':STR}
    schema=obj({'hook':obj(item),**{r:obj({'text':STR,**item}) for r in STRUCTURES[structure]}})
    prompt=base+'\n'+phase([124,126,127,128,132,133,138])+'\nAccroche déjà écrite (ne pas la réécrire) : '+angle['hook']+'\nRéponse promise : '+angle['payoff']+'\nStructure choisie : '+structure+'. Écris une histoire orale de 65 à 145 mots au total, avec des étapes différentes qui font progresser la curiosité. Les clés représentent les fonctions narratives, pas des écrans. Ne répète aucune phrase, ne rajoute aucun fait hors dossier. La chute répond à la promesse, sans CTA creux. Chaque unité cite au moins une notice P et une archive A effectivement pertinente; distinguer illustration de contexte et preuve directe. Reward : information nouvelle en 2 à 18 mots. Visual_claim : ce que le spectateur doit comprendre visuellement, 2 à 20 mots. Texte uniquement pour les unités après le hook.'
    if feedback:prompt+='\nCorrections précises : '+compact(feedback)
    name='compact_rewrite' if feedback else 'compact_script'
    try:
        result=stage(out,name,prompt,schema,lambda v:assemble(v,angle,structure,ids,archives),judge=judge,limit=1300)
    except (ValueError,RuntimeError,OSError) as exc:
        atomic(out/(name+'_repair.json'),{'strategy':'unit_by_unit','error':str(exc)[:800]})
        result={};roles=('hook',)+STRUCTURES[structure]
        for role in roles:
            def check(x):
                candidate={**result,role:x}
                part=assemble(candidate,angle,structure,ids,archives,partial=True)
                n=sum(len(tokens(b['text'])) for b in part['beats'])
                remaining=len(roles)-len(candidate)
                need(n+remaining*30>=65 and n+remaining*4<=145,'Budget de mots impossible')
                if not remaining:assemble(candidate,angle,structure,ids,archives)
            prompt_one=base+'\nAccroche fixée : '+angle['hook']+'\nChute promise : '+angle['payoff']+'\nÉcris uniquement la fonction '+role+'. '+('Ne réécris pas le texte de l’accroche.' if role=='hook' else 'Phrase orale de 14–25 mots, information nouvelle et vérifiable.')+'\nUnités déjà validées : '+compact(result)+'\nUne notice P et une archive A pertinentes; reward 2–18 mots; visual_claim 2–20 mots. N’ajoute aucun fait hors dossier.'
            if feedback:prompt_one+='\nCorrections : '+compact(feedback)
            result[role]=stage(out,name+'_'+role,prompt_one,schema['properties'][role],check,judge=judge,limit=420)
        atomic(out/(name+'_assembled.json'),result)
    return assemble(result,angle,structure,ids,archives)
