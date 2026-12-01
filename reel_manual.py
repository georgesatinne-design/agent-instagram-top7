"""Référentiel exécutable Illyadera, Manuel 9e art v1.0 (§8,118,23,38,A,B,C).
Ce module refuse les dossiers incomplets et ne confond jamais vérification de
structure avec validation documentaire, juridique ou perceptuelle."""
import json,math,statistics
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def policy():
    return json.loads((ROOT/'reel_reference/manual_v1.json').read_text(encoding='utf8'))
def need(ok,message):
    if not ok:raise ValueError(message)
def filled(x,keys):
    return all(isinstance(x.get(k),str) and x[k].strip() for k in keys)
def score_subject(ratings):
    p=policy()['editorial'];keys=set(p['simple_weights'])|set(p['weighted'])
    for k in keys:
        v=ratings.get(k,{})
        need(type(v.get('note')) is int and 1<=v['note']<=5 and filled(v,['why']),'Note non justifiée: '+k)
    simple=sum(ratings[k]['note'] for k in p['simple_weights'])
    weighted=sum(w*ratings[k]['note']/5 for k,w in p['weighted'].items())
    return {'simple_35':simple,'weighted_100':weighted,'classification':'prioritaire' if weighted>=85 else 'fort' if weighted>=70 else 'a_ameliorer' if weighted>=55 else 'a_retravailler','nature':'jugement éditorial, pas prédiction de vues'}
def validate_brief(m):
    p=policy();e=m['editorial'];h=m['hook']
    need(filled(e,['audience','secondary_audience','emotion','recipient','share_reason','promise','payoff','memorable','certainty','rights_status','cover_title','description','duration_reason','sound','hypothesis','voice_rights']),'Brief B.1 incomplet')
    need(e['model'] in p['editorial']['models'] and e['function'] in p['editorial']['functions'],'Modèle narratif invalide')
    need(e['certainty'] in ('confirmed','probable','contested'),'Fait non vérifié')
    need(e['rights_status'] in ('preview_only','cleared'),'Droits inconnus: rendu bloqué')
    sources={x['id']:x for x in e['sources']}
    need(len(sources)==len(e['sources']) and bool(sources),'Sources absentes ou doublon')
    for s in sources.values():
        need(filled(s,['url','reference','kind','checked','supports']) and s['url'].startswith('https://'),'Référence documentaire incomplète')
    for b in m['beats']:
        need(filled(b,['information','focal','justification','asset_function','narrative_value','risk','sound','transition_reason']),'Fiche de plan B.4 incomplète')
        need(b.get('proof') and set(b['proof'])<=set(sources),'Plan non documenté')
        need(b['asset_function'] in ('proof','context','ambience','schematic'),'Fonction de ressource invalide')
    score=score_subject(e['ratings'])
    need(e['ratings']['fiabilite']['note']>=3,'Fiabilité insuffisante indépendamment du score')
    hooks=e['hooks'];priority=e.get('priority') or score['weighted_100']>=85
    need(len(hooks)>=(10 if priority else 5),'Variantes accroche insuffisantes')
    need(len({x['id'] for x in hooks})==len(hooks),'Accroches dupliquées')
    need(len({x['spoken'] for x in hooks})==len(hooks),'Variantes identiques')
    for x in hooks:
        need(filled(x,['type','spoken','screen','visual','reason']) and x.get('source') in sources,'Variante sans justification')
        need(all(type(x.get(k)) is int and 1<=x[k]<=5 for k in ('clarity','curiosity','fidelity','proof','mute','friction')),'Notes accroche invalides')
    chosen=[x for x in hooks if x.get('selected')]
    need(len(chosen)==1 and chosen[0]['spoken']==m['beats'][0]['text'] and chosen[0]['fidelity']==5,'Accroche choisie différente du scénario ou infidèle')
    visual=e['visual_hooks']
    need(len(visual)>=(3 if priority else 1) and sum(bool(x.get('selected')) for x in visual)==1,'Composition initiale non sélectionnée')
    for x in visual:need(filled(x,['composition','focal','risk']),'Composition initiale incomplète')
    need(len(e['cover_title'].split())<=7,'Titre couverture trop long')
    return {'manual':p['version'],'score':score,'hook_selected':chosen[0]['id'],'hook_count':len(hooks),'rights_status':e['rights_status'],'production':'preview_only'}

def srt_stamp(t):
    ms=round(t*1000);h,ms=divmod(ms,3600000);m,ms=divmod(ms,60000);s,ms=divmod(ms,1000)
    return f'{h:02}:{m:02}:{s:02},{ms:03}'
def write_srt(shots,path):
    lines=[];n=0
    for s in shots:
        c=s['captions']
        for i,x in enumerate(c):
            z=c[i+1]['start'] if i+1<len(c) else s['end']
            need(z>x['start'],'Sous-titre vide')
            n+=1;lines.extend([str(n),srt_stamp(x['start'])+' --> '+srt_stamp(z),x['text'],''])
    path.write_text('\n'.join(lines),encoding='utf8')
def dossier(m,shots,assets,duration,audit,out):
    p=policy();brief=validate_brief(m);e=m['editorial'];catalog={a['id']:a for a in assets}
    resources=[]
    for a in assets:
        resources.append({k:a.get(k) for k in ('id','path','sha256','notice','name','kind','function','subjects','rights_status','integrity','licence','author','edition','resolution')})
    rows=[]
    for i,s in enumerate(shots):
        sources=[catalog[x]['notice'] for x in s['assets']]
        rows.append({'id':f'P{i+1:03}','start':s['start'],'end':s['end'],'duration':s['end']-s['start'],'frames':round(s['end']*30)-round(s['start']*30),'timing':'mesure ASR','voice':s['text'],'function':s['narrative_value'],'sources':sources,'proof':s['proof'],'point_focal':s['focal'],'template':s['template'],'visual_function':s['asset_function'],'events':s['events'],'action_at':s.get('action_at'),'transition':s['transition'],'transition_reason':s['transition_reason'],'transform':'cadrage fixe; apparition ou trajectoire bornée sur événement; pas de zoom périodique','text':s.get('headline'),'captions':s['captions'],'sound':s['sound'],'justification':s['justification'],'risk':s['risk'],'controls':'timing et pertinence structurelle; validation perceptuelle requise'})
    rewards=[s['start'] for s in shots if s['narrative_value'] in ('hook','micro_reward','rehook','reveal','payoff')]
    report={**brief,'brief':e,'resources':resources,'plans':rows,'duration_s':duration,'voice_wpm':audit.get('wpm'),'asr_coverage':audit.get('coverage'),'reward_times':rewards,'max_reward_gap_s':max(b-a for a,b in zip(rewards,rewards[1:])) if len(rewards)>1 else None,'guidance':p['timing'],'publication':False}
    write_srt(shots,out/'captions.srt')
    (out/'production_dossier.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    (out/'description.txt').write_text(e['description']+'\n\nSources :\n'+'\n'.join(x['url'] for x in e['sources'])+'\nCrédits :\n'+'\n'.join(dict.fromkeys(a['notice'] for a in assets))+'\nVoix synthétique '+str(audit.get('engine','non identifié'))+' / '+str(audit.get('voice','non identifiée'))+' — attribution et licence à vérifier avant diffusion.\n',encoding='utf8')
    return report
def checklist(out,dossier,technical,motion,sound):
    p=policy();auto={'direct_hook':'contract','one_promise':'declared','semantic_images':'structural','caption_sync':'ASR','motivated_motion':'encoded motion check','transitions':'storyboard','safe_text':'actual text bounds','sfx_sync':'event anchors'}
    tech={k:{'state':'A_VERIFIER','evidence':None} for k in p['qa']['technical']}
    for k,v in auto.items():tech[k]={'state':'CONTROLE_PARTIEL' if k in ('one_promise','semantic_images','caption_sync') else 'CONTROLE_AUTO','evidence':v}
    strategy={k:{'state':'A_VERIFIER','evidence':None} for k in p['qa']['strategic']}
    for k in ('audience','emotion','recipient','hooks','spoken_hook','triple_hook','progression','real_rehooks','focus','payoff','retell','original_value'):
        strategy[k]={'state':'DOCUMENTE_A_REVOIR','evidence':'production_dossier.json'}
    report={'manual':p['version'],'technical_20':tech,'strategic_27':strategy,'encoding':technical,'motion':motion,'sound':sound,'human_review':{k:'NON_REALISE' for k in p['qa']['human_required']},'publication_allowed':False,'blockers':['Validation artistique de la vidéo réelle','Droits et attribution voix/ressources avant diffusion','Éligibilité et règles du compte à vérifier'],'metrics':'non mesurées avant publication'}
    (out/'validation_manual.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    return report
