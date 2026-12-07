"""Un stock prêt désigne un jeu d'images utilisable, pas un simple statut."""
from pathlib import Path
import hashlib
import datetime as dt
from .catalogue import CONFIG,read,fingerprint
from media_integrite import read_photo_cache

def pack(fact,files,proofs,state):
    state=Path(state).resolve()
    if len(files)!=len(proofs) or len(files)<3:return None
    rows=[]
    for file,proof in zip(files,proofs):
        p=Path(file).resolve()
        if not p.is_relative_to(state) or not p.is_file():return None
        if proof.get('fact_id')!=fact['id'] or not proof.get('pertinence'):return None
        if not read_photo_cache(p,p.with_suffix('.json'),expected_notice=proof.get('url_commons')):return None
        if hashlib.sha256(p.read_bytes()).hexdigest()!=proof.get('sha256'):return None
        rows.append({'fichier':p.relative_to(state).as_posix(),'preuve':proof})
    if len({x['preuve'].get('page') for x in rows})!=len(rows) or 1 not in {x['preuve'].get('page') for x in rows}:return None
    if len({x['preuve'].get('sha256') for x in rows})!=len(rows):return None
    return {'empreinte_fait':fingerprint(fact),'medias':rows}

def restore(fact,state,record=None):
    state=Path(state).resolve()
    if record is None:record=(read(state/'stock_photos_verifiees.json',{}) or {}).get(fact['id'],{})
    if not isinstance(record,dict) or record.get('statut')!='PRET' or record.get('empreinte_fait')!=fingerprint(fact):return None
    try:
        rows=record['medias']
        paths=[state/x['fichier'] for x in rows]
        proofs=[x['preuve'] for x in rows]
        if not pack(fact,paths,proofs,state):return None
        return paths,proofs
    except (KeyError,TypeError,ValueError,OSError):return None

def fresh_record(record,now):
    """La date de qualification fait partie de la preuve de disponibilité."""
    try:
        when=dt.datetime.fromisoformat(record['date_controle'])
        age=now-when
        return dt.timedelta(0)<=age<dt.timedelta(days=CONFIG.get('stock_validite_jours',21))
    except (ValueError,TypeError,KeyError,AttributeError):
        return False

def restore_fresh(fact,state,now,record=None):
    if record is None:record=(read(Path(state)/'stock_photos_verifiees.json',{}) or {}).get(fact['id'],{})
    return restore(fact,state,record) if fresh_record(record,now) else None
