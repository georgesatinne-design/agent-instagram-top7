"""Détecte les créneaux à venir sans reçu, y compris quand un workflow est vert."""
import datetime as dt
import json
from pathlib import Path
from calendrier_editorial import aware,slot_on,reserved_kind,parse_due
from historique_editions import edition_key

def check_slots(root,now):
    root=Path(root);local=aware(now);receipts={};alerts=[]
    for folder in ('buffer_receipts','manga_buffer_receipts','comics_buffer_receipts'):
        for p in (root/folder).glob('*.json'):
            try:
                r=json.loads(p.read_text(encoding='utf8'))
                if r.get('statut')!='POST_PROGRAMME' or not r.get('id_buffer'):continue
                kind,_=edition_key(r['edition']);due=parse_due(r['date_programmee_utc'])
                receipts.setdefault((kind,due),set()).add(r['id_buffer'])
            except (OSError,ValueError,KeyError,TypeError,AttributeError):continue
    for i in range(-1,8):
        day=local.date()+dt.timedelta(days=i);kind=reserved_kind(day)
        if kind not in ('BD','MANGA','COMICS_HEBDO','COMICS_MENSUEL'):continue
        due=slot_on(day);delta=due-local
        count=len(receipts.get((kind,due),set()))
        if count>1 or (not count and -dt.timedelta(hours=24)<=delta<=dt.timedelta(hours=36)):
            alerts.append({'format':kind,'creneau':due.isoformat(),'etat':'DOUBLON_RECU' if count>1 else 'CRENEAU_SANS_RECU'})
    return {'alertes':alerts,'limite':'Reçus uniquement; contrôler aussi la file Buffer. Aucune mutation.'}
