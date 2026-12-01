"""Editorial contract: curiosity -> genuine reward, not engagement bait.
A declared reward is a hypothesis, never evidence of spectator satisfaction.
"""
from reel_manual import need
from reel_voice_language import tokens
import re
def review(m,shots=None):
    need(m.get('narrative_version'),'Version narrative absente')
    opened=set();resolved=set();seen=set();rows=[];warnings=[]
    beats=shots if shots is not None else m['beats'];clock=0
    for i,b in enumerate(beats):
        q=b.get('curiosity',{})
        need(q.get('new_information') and q.get('reward') and b.get('proof'),'Récompense sans information ou preuve')
        key=tuple(tokens(q['new_information']))
        need(key not in seen,'Information répétée comme nouvelle');seen.add(key)
        for k in q.get('opens',[]):
            need(k not in opened|resolved,'Boucle dupliquée');opened.add(k)
        for k in q.get('closes',[]):
            need(k in opened,'Réponse sans question');opened.remove(k);resolved.add(k)
        start=b.get('start',clock);end=b.get('end',start+len(tokens(b['text']))*60/155);clock=end
        need(not re.search(r"attendez la fin|99\s*%|personne ne connaît|vous n.allez jamais croire",b['text'],re.I),'Promesse artificielle')
        if len(tokens(b['text']))>26:warnings.append({'beat':i+1,'code':'DENSITE_A_RELIRE'})
        if end-start>7:warnings.append({'beat':i+1,'code':'RECOMPENSE_A_LOCALISER','duration':round(end-start,2)})
        rows.append({'beat':i+1,'start':start,'end':end,'new_information':q['new_information'],'reward':q['reward'],'unresolved':sorted(opened),'proof':b['proof']})
    need(not opened,'Promesse non tenue')
    need(resolved,'Aucune boucle documentée')
    if rows[0]['end']>5:warnings.append({'code':'PREMIERE_RECOMPENSE_TARDIVE','second':rows[0]['end']})
    return {'beats':rows,'warnings':warnings,'resolved':sorted(resolved),'timing':'mesure' if shots is not None else 'cible',
            'human_review_required':True,'retention_measured':False,'publication_allowed':False}
