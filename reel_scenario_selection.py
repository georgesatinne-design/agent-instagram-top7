"""Compare full narratives, not just openings (manual §§14–23, 120–131, A.2).
Only explicit documentary formulations may enter the comparison. Heuristics are
editorial aids, not measurements of spectator emotion or prediction of success.
"""
import re
from reel_manual import need
from reel_editorial_decisions import compile_manifest,generate_hooks,attention_report
from reel_editorial_review import review_manifest
from reel_voice_language import tokens

def evaluate(m):
    attention=attention_report(m); review=review_manifest(m)
    beats=m['beats']; chosen=next(h for h in m['editorial']['hooks'] if h['selected'])
    words=[len(tokens(b['text'])) for b in beats]
    dense=sum(max(0,n-22) for n in words)
    dates=sum(max(0,len(re.findall(r'\b(?:18|19|20)\d{2}\b',b['text']))-1) for b in beats)
    # First actual answer or discovery; a question is never counted as a reward.
    rewards=[p['start'] for p in attention['plans'] if p['reward']]
    first=attention['plans'][1]['start'] if chosen['question'] and len(beats)>1 else (0 if not chosen['question'] else None)
    if rewards and first is not None:first=min(first,rewards[0])
    duration=sum(words)*60/155
    return {'hook_id':chosen['id'],'opening_question':chosen['question'],
            'words':sum(words),'duration_target_s':round(duration,2),'first_answer_target_s':round(first,2) if first is not None else None,
            'dense_excess_words':dense,'date_overload':dates,
            'warnings':review['warnings'],'blocking':review['blocking'],
            'script':[{'claim':b.get('claim_id'),'role':b['role'],'text':b['text'],'proof':b['proof'],'visual':b['visual'],'wording_basis':b.get('wording_basis')} for b in beats],
            'promise':m['editorial']['promise'],'payoff':m['editorial']['payoff'],
            'assessment':'indices éditoriaux structurels; durée cible, jamais rétention observée'}

def choose_scenario(d):
    rows=[];valid=[];seen=set()
    for h in generate_hooks(d):
        for compact in (False,True):
            label=h['id']+('-COURT' if compact else '-INTEGRAL')
            try:
                m=compile_manifest(d,hook_id=h['id'],compact=compact)
                sig=tuple(b['text'] for b in m['beats'])
                if sig in seen:continue
                seen.add(sig)
                row=evaluate(m);row.update(id=label,compact=compact)
                # Hard blockers first, then comparative friction, delay, and duration.
                # A short script is not always better: below 20s is a review flag, not a prohibition.
                key=(len(row['blocking']),row['dense_excess_words']+row['date_overload']*4,
                     max(0,(row['first_answer_target_s'] or 0)-3),
                     max(0,20-row['duration_target_s'],row['duration_target_s']-60),
                     len(row['warnings']),0 if h['question'] else 1,row['words'],label)
                rows.append(row)
                if not row['blocking']:valid.append((key,m,row))
            except ValueError as exc:
                rows.append({'id':label,'status':'REFUSE','reason':str(exc)})
    need(valid,'Aucun scénario complet admissible')
    _,selected,best=min(valid,key=lambda x:x[0])
    selected['generated']['scenario_id']=best['id']
    return selected,{'selected':best['id'],'candidates':rows,'admissible_count':len(valid),
          'publication_allowed':False,'perceptual_review':False,
          'selection_reason':'Prérequis et preuves, friction, délai de réponse, durée adaptée, alertes; choix provisoire à écouter.',
          'limit':'Formulations déjà annotées et comparées, pas de réécriture libre ni d’évaluation psychologique mesurée.'}
