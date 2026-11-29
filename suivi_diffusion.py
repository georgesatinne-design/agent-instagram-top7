"""Contrôle des reçus Tops passés à partir de la liste Buffer sent complète.
Un statut sent est une confirmation Buffer, pas une observation directe Instagram.
"""
import datetime as dt
import json
from collections import Counter
from pathlib import Path
from calendrier_editorial import parse_due
from historique_editions import edition_key
from audit_buffer import category
from anecdotes_auto.buffer import is_story

def audit_sent_tops(root,posts,now):
    root=Path(root);counts=Counter();index={};details=[]
    for p in posts:
        if p.get('id'):index.setdefault(p['id'],[]).append(p)
    for folder in ('buffer_receipts','manga_buffer_receipts','comics_buffer_receipts'):
        for path in (root/folder).glob('*.json'):
            try:
                r=json.loads(path.read_text(encoding='utf8'))
                if r.get('statut')!='POST_PROGRAMME':continue
                due=parse_due(r['date_programmee_utc'])
                age=now-due
                if not dt.timedelta(hours=3)<=age<=dt.timedelta(days=14):continue
                kind,_=edition_key(r['edition'])
                matches=index.get(r['id_buffer'],[])
                if len(matches)==1:
                    p=matches[0]
                    if not is_story(p) and category(p.get('text',''))==kind and parse_due(p['dueAt'])==due:
                        counts['envoye_confirme_par_buffer']+=1
                    else:
                        counts['discordance']+=1
                        details.append({'edition':r['edition'],'motifs':[name for name,ok in [('format',not is_story(p) and category(p.get('text',''))==kind),('date',parse_due(p['dueAt'])==due)] if not ok]})
                else:
                    counts['diffusion_non_confirmee']+=1
                    details.append({'edition':r['edition'],'motifs':['absence_ou_identifiant_ambigu']})
            except (OSError,ValueError,TypeError,KeyError,AttributeError):counts['recu_non_interpretable']+=1
    return {'etat':'ECARTS_A_EXAMINER' if any(counts[k] for k in ('discordance','diffusion_non_confirmee','recu_non_interpretable')) else 'CONTROLE_TERMINE',
            'totaux':dict(counts),'ecarts':details,'fenetre_jours':14,'limite':'Buffer sent, pas preuve directe Instagram; aucun renvoi automatique.'}
