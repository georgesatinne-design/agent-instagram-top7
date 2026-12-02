"""Narrative ledger, independent of the model. Laboratory only."""
def need(ok,message):
    if not ok:raise ValueError(message)
def validate_arc(brief,units,reserved):
    known=set();pending=set();answered=set();rows=[]
    ids={c['id'] for c in brief['claims']};reserved=set(reserved)
    need(4<=len(units)<=10 and units[0]['role']=='hook' and units[-1]['role']=='payoff','Arc invalide')
    need(sum(u['role']=='reveal' for u in units)==1,'Révélation unique requise')
    for i,u in enumerate(units):
        claims=set(u['claims']);fresh=claims-known
        opening=set(u.get('opens',[]));closing=set(u.get('closes',[]))
        need(claims and claims<=ids,'Fait non documenté')
        need(not fresh&reserved or u['role']=='reveal','Révélation prématurée')
        need(u['role']=='payoff' or bool(fresh),'Unité sans information nouvelle')
        need(not opening&(pending|answered) and closing<=pending,'Questions incohérentes')
        before={'known':sorted(known),'pending':sorted(pending),'answered':sorted(answered)}
        known.update(fresh);pending.update(opening);pending-=closing;answered.update(closing)
        rows.append({'unit':i+1,'before':before,'fresh':sorted(fresh),'after':{'known':sorted(known),'pending':sorted(pending),'answered':sorted(answered)}})
    need(not pending and set(brief['required_claims'])<=known and reserved<=known,'Promesse non résolue')
    return rows
