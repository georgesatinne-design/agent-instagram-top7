"""Décisions éditoriales et attention (§1–5, 8, 118, 120–145, annexes A/B).
Aucun score ne prédit les vues. Les sources et associations image/assertion
sont des entrées documentaires, pas des connaissances déduites d'un titre.
Les brouillons ne sont jamais une autorisation de diffusion.
"""
import argparse
import copy
import json
import re
from pathlib import Path
from reel_manual import policy, score_subject, need, filled, validate_brief
from reel_sync_story import tokens

ROLE = {'context':'context','micro_reward':'action','rehook':'conflict',
        'reveal':'reveal','payoff':'payoff'}
INTENT = {
    'hook':('attirer, intriguer','Je reconnais le sujet ; pourquoi est-ce intéressant ?'),
    'context':('retenir','Je comprends le minimum nécessaire.'),
    'micro_reward':('récompenser, retenir','Je découvre quelque chose de nouveau.'),
    'rehook':('intriguer, retenir','Une question reste ouverte, je veux sa réponse.'),
    'reveal':('récompenser, marquer','Je comprends la réponse et sa preuve.'),
    'payoff':('marquer, convertir','Je peux raconter cette découverte à quelqu’un.'),
}

def select_subject(candidates, excluded=()):
    """Comparer des évaluations justifiées, exclure faits et droits insuffisants."""
    accepted=[]; rejected=[]
    for item in candidates:
        try:
            need(item['fact_id'] not in excluded,'Sujet exclu ou déjà utilisé')
            e=item['editorial']
            need(e['certainty']=='confirmed','Fait non confirmé')
            need(e['rights_status'] in ('preview_only','cleared'),'Droits inconnus')
            need(e.get('sources') and all(filled(s,['id','url','supports','checked','reference','kind']) and s['url'].startswith('https://') for s in e['sources']),'Sources absentes')
            need(e['ratings']['fiabilite']['note']>=3,'Fiabilité bloquante')
            score=score_subject(e['ratings'])
            need(score['weighted_100']>=55 and score['simple_35']>=21,'Angle à retravailler')
            accepted.append({'fact_id':item['fact_id'],'score':score})
        except (ValueError, KeyError, TypeError) as exc:
            rejected.append({'fact_id':item.get('fact_id'),'reason':str(exc)})
    accepted.sort(key=lambda x:(-x['score']['weighted_100'],-x['score']['simple_35'],x['fact_id']))
    return {'selected':accepted[0]['fact_id'] if accepted else None,'ranking':accepted,
            'rejected':rejected,'nature':'comparaison de jugements éditoriaux fournis, non mesure audience'}

def assets_for_claim(assets, claim):
    """Sélectionner exclusivement des associations documentées, pas des mots-clés."""
    choices=[a for a in assets if claim['id'] in a.get('claim_ids',[])
             and a.get('kind')=='archive' and a.get('rights_status') in ('preview_only','cleared')
             and a.get('sha256') and a.get('subjects') and a.get('integrity')]
    return sorted(choices,key=lambda a:(a.get('function')!='proof',-a.get('vertical',0),a['id']))

def generate_hooks(d):
    """Propositions factuelles et questions spécifiques, issues de l'annotation.
    Les notes sont des heuristiques explicitement provisoires, non un jugement humain.
    Ne pas multiplier les paraphrases pour atteindre artificiellement le quota.
    """
    subject=d['subject']; variants=[]; seen=set()
    for c in d['claims']:
        if not c.get('opening') or c['role'] in ('reveal','payoff'):continue
        assets=assets_for_claim(d['assets'],c)
        if not assets or assets[0].get('function')!='proof':continue
        for mechanism, phrase, answer in [('fait',c['text'],None)]+[(q['type'],q['text'],q.get('answer_claim')) for q in c.get('questions',[])]:
            if not phrase.strip():continue
            # Preserve the annotated wording, with a named subject first.
            spoken=phrase if tokens(phrase)[:len(tokens(subject))]==tokens(subject) else subject+' : '+phrase
            sig=tuple(tokens(spoken))
            if sig in seen:continue
            if re.search(r"personne ne connaît|99\s*%|attendez la fin|vous n.êtes pas prêts|caché la vérité",spoken,re.I):continue
            if len(spoken.split())>19:continue
            seen.add(sig)
            n=len(spoken.split())
            question=phrase.rstrip().endswith('?')
            notes={'clarity':5 if n<=12 else 3,'curiosity':5 if question else 3,
                   'fidelity':5,'proof':5,'mute':4,'friction':5 if n<=12 else 3}
            variants.append({'id':f'H{len(variants)+1:02}','type':mechanism,'spoken':spoken,
                 'screen':c['headline'],'visual':assets[0]['name'],'reason':'Formulation issue du dossier; longueur et preuve associée; intérêt à évaluer.',
                 'source':c['proof'][0],'claim':c['id'],'asset':assets[0]['id'],
                 'duration_target_s':round(n*60/155,2),'question':question,'answer_claim':answer,'selected':False,
                 'assessment':'heuristique de brouillon, fidélité structurelle seulement',**notes})
    return variants

def compile_manifest(d,*,hook_id=None,compact=False):
    """Construire un manifeste de prévisualisation à partir d'un dossier annoté.
    Ne crée ni fait, ni relation causale, ni localisation de détail non fournis.
    """
    e=copy.deepcopy(d['editorial']); claims=copy.deepcopy(d['claims']);assets=copy.deepcopy(d['assets'])
    need(select_subject([d])['selected']==d['fact_id'],'Sujet non admissible')
    need(filled(d,['subject','category','title','fact_id','edition_id']),'Identité manquante')
    need(d['category'] in ('BD','Manga','Comics'),'Univers non reconnu')
    need(len(claims)>=3 and claims[-1]['role']=='payoff' and any(c['role']=='reveal' for c in claims[:-1]),'Révélation ou conclusion absente')
    need(len({c['id'] for c in claims})==len(claims),'Identifiant assertion dupliqué')
    src={s['id']:s for s in e['sources']}
    for c in claims:
        need(c['role'] in ROLE and filled(c,['id','text','headline','information','focal','risk']),'Assertion non annotée')
        need(c.get('proof') and set(c['proof'])<=set(src),'Assertion non sourcée')
        need(assets_for_claim(assets,c),'Aucune archive reliée à '+c['id'])
        if c.get('causal_link'):
            need(c['causal_link'] in c['proof'],'Causalité sans référence')
    need(len({tuple(tokens(c['text'])) for c in claims})==len(claims),'Répétition exacte de narration')
    hooks=generate_hooks(d); priority=e.get('priority') or score_subject(e['ratings'])['weighted_100']>=85
    minimum=policy()['editorial']['priority_hook_min' if priority else 'hook_min']
    need(len(hooks)>=minimum,'Accroches spécifiques insuffisantes; enrichir la recherche')
    hooks.sort(key=lambda h:(-sum(h[k] for k in ('clarity','curiosity','fidelity','proof','mute','friction')),h['id']))
    # Only open with a claim whose prerequisites are available at frame zero.
    eligible=[h for h in hooks if not next(c for c in claims if c['id']==h['claim']).get('requires')]
    need(eligible,'Aucune accroche sans prérequis narratif')
    eligible=[h for h in eligible if not h['question'] or h.get('answer_claim')==h['claim']]
    need(eligible,'Aucune accroche avec réponse documentée et accessible')
    chosen=next((h for h in eligible if hook_id is None or h['id']==hook_id),None)
    need(chosen is not None,'Accroche non admissible pour ce récit')
    chosen['selected']=True
    first=next(c for c in claims if c['id']==chosen['claim'])
    # A question needs a prompt answer; direct assertion already delivers its information.
    remaining=[c for c in claims if c['id']!=first['id']]
    if chosen['question']:remaining=[first]+remaining
    available=set() if chosen['question'] else {first['id']}
    for c in remaining:
        need(set(c.get('requires',[]))<=available,'Prérequis narratif absent : '+c['id'])
        available.add(c['id'])
    need(any(c['role']=='reveal' for c in remaining),'Révélation absorbée dans le hook')
    catalog={a['id']:a for a in assets}
    first_asset=catalog[chosen['asset']]
    compositions=[]
    for a in assets_for_claim(assets,first):
        if a.get('function')!='proof':continue
        compositions.append({'id':f'V{len(compositions)+1:02}','composition':'Archive '+a['name']+' ; sujet et enjeu lisibles',
                             'focal':first['focal'],'risk':first['risk'],'asset':a['id'],'selected':a['id']==first_asset['id']})
    need(len(compositions)>=(3 if priority else 1),'Compositions visuelles prouvées insuffisantes')
    def beat(c,a,role,spoken=None):
        crop=c.get('crops',{}).get(a['id'])
        mode='proof_hook' if role=='hook' else 'ending' if role=='payoff' else 'reveal' if role=='reveal' else 'detail' if crop else 'document'
        comparison=c.get('comparison') if role!='hook' else None
        if comparison:
            ids=comparison['assets']
            need(len(ids)==2 and len(set(ids))==2 and a['id'] in ids,'Comparaison sans deux documents distincts')
            need(set(ids)<={x['id'] for x in assets_for_claim(assets,c)},'Comparaison non documentée')
            need(len(comparison['labels'])==2 and filled(comparison,['reason']),'Comparaison sans étiquettes ni justification')
            mode='comparison'
        # Compact versions are explicitly annotated, never generated by deleting arbitrary words.
        text=c.get('short_text',c['text']) if compact else c['text']
        need(isinstance(text,str) and text.strip(),'Formulation orale absente')
        return {'role':role,'text':spoken or text,'subjects':a['subjects'],'subject_required':True,
                'visual':{'mode':mode,'asset':a['id'],'crop':crop,'headline':c['headline'],'translation':'',**({'comparison':comparison} if comparison else {})},
                'information':c['information'],'focal':c['focal'],'justification':'Archive reliée à '+c['id']+' ; '+c['information'],
                'proof':c['proof'],'asset_function':a.get('function','context'),
                'narrative_value':'hook' if role=='hook' else c['role'],'risk':c['risk'],
                'sound':'voice_only','transition_reason':'Nouvelle information ou temps d’observation',
                'claim_id':c['id'],'requires':c.get('requires',[]),'observation_reason':c.get('observation_reason'),
                'wording_basis':'accroche annotée' if spoken else 'formulation courte annotée' if compact and c.get('short_text') else 'assertion annotée',
                'visual_evidence_level':c.get('visual_evidence_level','non_evalue'),
                'visual_reading':c.get('visual_reading') if role!='hook' else None}
    beats=[beat(first,first_asset,'hook',chosen['spoken'])]
    # For the question, explicitly distinguish the promise from its answer.
    if chosen['question']:beats[0]['information']='Question : '+chosen['spoken']
    previous=first_asset['id']
    for c in remaining:
        opts=assets_for_claim(assets,c)
        a=min(opts,key=lambda x:(x.get('function')!='proof',x['id']==previous,-x.get('vertical',0),x['id']))
        beats.append(beat(c,a,ROLE[c['role']]))
        previous=a['id']
    e.update(hooks=hooks,visual_hooks=compositions,rights_status='preview_only')
    label={'BD':'ANECDOTE BD','Manga':'ANECDOTE MANGA','Comics':'ANECDOTE COMICS'}[d['category']]
    m={'fact_id':d['fact_id'],'edition_id':d['edition_id'],'title':d['title'],'editorial':e,
       'hook':{'subject':d['subject'],'category':d['category'],'benefit':chosen['screen'],'format':label,
               'image_subjects':first_asset['subjects'],'spoken_prefix':d['subject'],'proof':src[chosen['source']]['url']},
       'assets':assets,'beats':beats,'generated':{'engine':'documentary_decisions_v2','publication_allowed':False,'review_required':True},
       'claim_contract':{'opening_claim':first['id'],'opening_question':chosen['question'],'answer_claim':chosen.get('answer_claim'),'claims':[{'id':c['id'],'requires':c.get('requires',[]),'proof':c['proof'],'role':c['role'],'wordings':[c['text']]+([c['short_text']] if c.get('short_text') else [])} for c in claims]}}
    validate_brief(m)
    return m

def attention_report(m, shots=None):
    """Intentions spectateur, cinq rythmes et alertes §126–141.
    Les temps de brouillon ne sont jamais présentés comme une mesure de rétention.
    """
    e=m['editorial']; rows=[]; warnings=[]; seen=set(); clock=0.
    wpm=sum(policy()['timing']['voice_wpm_reference'])/2
    for i,b in enumerate(shots if shots is not None else m['beats']):
        n=len(b['text'].split())
        start=b['start'] if shots is not None else clock
        end=b['end'] if shots is not None else start+n*60/wpm
        clock=end; role=b['narrative_value']; mission,reaction=INTENT.get(role,('retenir','Je comprends la progression.'))
        signature=tuple(tokens(b['information']))
        if signature in seen:warnings.append({'plan':i+1,'code':'INFORMATION_REPETEE','reason':'Vérifier si la répétition apporte une compréhension nouvelle.'})
        seen.add(signature)
        v=b.get('visual',{}); prev=rows[-1] if rows else None
        rows.append({'plan':i+1,'start':round(start,3),'end':round(end,3),'time_basis':'mesure ASR' if shots is not None else 'cible',
                     'mission':mission,'reaction_intended':reaction,'information':b['information'],
                     'proof':b['proof'],'point_focal':b['focal'],'visual':v.get('asset'),
                     'rhythms':{'visual':v.get('mode','à définir'),'sound':b['sound'],'narrative':role,
                                'information':b['information'],'emotion':e['emotion']},
                     'transition':b['transition_reason'],'risk':b['risk'],
                     'continuity':'même archive' if prev and prev['visual']==v.get('asset') else 'nouveau document',
                     'reward':role in ('micro_reward','reveal','payoff')})
    rewards=[x['start'] for x in rows if x['reward']]
    if not rewards:warnings.append({'code':'RECOMPENSE_ABSENTE'})
    else:
        if rewards[0]>8:warnings.append({'code':'PREMIERE_RECOMPENSE_TARDIVE','seconds':rewards[0]})
        for a,b in zip(rewards,rewards[1:]):
            if b-a>7:warnings.append({'code':'INTERVALLE_A_JUSTIFIER','seconds':round(b-a,2),'reason':'§127 : repère 3–7 s, sauf observation utile.'})
    if clock<20 or clock>60:warnings.append({'code':'DUREE_A_REVOIR','seconds':round(clock,2)})
    return {'time_basis':'mesure ASR' if shots is not None else 'cible','duration_s':round(clock,3),
            'four_pillars':{'subject':score_subject(e['ratings']),'scenario':e['promise'],'montage':'direction du regard et preuve','revelation':e['payoff']},
            'audience':{'primary':e['audience'],'secondary':e['secondary_audience'],'emotion':e['emotion'],'share_recipient':e['recipient'],'share_reason':e['share_reason'],'memorable':e['memorable']},
            'plans':rows,'warnings':warnings,'retention_measured':False,'publication_allowed':False,
            'review':'intentions éditoriales, non réactions observées; contrôle artistique et documentaire indispensable'}

def write_report(m,out,shots=None):
    r=attention_report(m,shots)
    path=Path(out)/('attention_measured.json' if shots is not None else 'attention_target.json')
    path.write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf8')
    return r

def main():
    a=argparse.ArgumentParser()
    a.add_argument('--dossier',type=Path,required=True)
    a.add_argument('--out',type=Path,required=True)
    args=a.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    from reel_scenario_selection import choose_scenario
    m,comparison=choose_scenario(json.loads(args.dossier.read_text(encoding='utf8')))
    (args.out/'scenario_comparison.json').write_text(json.dumps(comparison,ensure_ascii=False,indent=2),encoding='utf8')
    (args.out/'manifest.json').write_text(json.dumps(m,ensure_ascii=False,indent=2),encoding='utf8')
    write_report(m,args.out)

if __name__=='__main__':main()
