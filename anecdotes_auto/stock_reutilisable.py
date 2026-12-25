"""Un stock prêt désigne un jeu d'images utilisable, pas un simple statut."""
from pathlib import Path
import hashlib
import datetime as dt
from .catalogue import read,fingerprint,CONFIG
from media_integrite import read_photo_cache

def pack(fact,files,proofs,state):
    state=Path(state).resolve()
    if len(files)!=len(proofs) or len(files)<3:return None
    rows=[]
    for file,proof in zip(files,proofs):
        p=Path(file).resolve()
        if not p.is_relative_to(state) or not p.is_file():return None
        if not isinstance(proof,dict) or type(proof.get('page')) is not int or not 1<=proof['page']<=5:return None
        if not all(isinstance(proof.get(k),str) and proof[k].strip() for k in ('url_commons','licence','pertinence')):return None
        if proof.get('fact_id')!=fact['id'] or not proof.get('pertinence'):return None
        if not proof.get('url_commons') or not proof.get('licence') or proof.get('illustration_IA') is True:return None
        cached=read_photo_cache(p,p.with_suffix('.json'),expected_notice=proof['url_commons'])
        if not cached:return None
        # Le manifeste ne peut pas substituer une licence à celle de la notice vérifiée.
        for field in ('licence','licence_url','auteur','image_url','original_sha256'):
            if cached.get(field)!=proof.get(field):return None
        if hashlib.sha256(p.read_bytes()).hexdigest()!=proof.get('sha256'):return None
        rows.append({'fichier':p.relative_to(state).as_posix(),'preuve':proof})
    if len({x['preuve'].get('page') for x in rows})!=len(rows) or 1 not in {x['preuve'].get('page') for x in rows}:return None
    if len({x['preuve'].get('sha256') for x in rows})!=len(rows):return None
    if len({x['preuve']['url_commons'] for x in rows})!=len(rows):return None
    return {'empreinte_fait':fingerprint(fact),'medias':rows}

def restore(fact,state,record=None,*,now=None):
    state=Path(state).resolve()
    if record is None:
        try:manifest=read(state/'stock_photos_verifiees.json',{})
        except (ValueError,OSError):return None
        if not isinstance(manifest,dict):return None
        record=manifest.get(fact['id'],{})
    now=now or dt.datetime.now(dt.timezone.utc)
    if now is not None:
        try:
            age=now-dt.datetime.fromisoformat(record['date_controle'])
            if not dt.timedelta(0)<=age<dt.timedelta(days=CONFIG.get('stock_validite_jours',21)):return None
        except (KeyError,TypeError,ValueError,AttributeError):return None
    if not isinstance(record,dict) or record.get('statut')!='PRET' or record.get('empreinte_fait')!=fingerprint(fact):return None
    try:
        rows=record['medias']
        paths=[state/x['fichier'] for x in rows]
        proofs=[x['preuve'] for x in rows]
        if not pack(fact,paths,proofs,state):return None
        return paths,proofs
    except (KeyError,TypeError,ValueError,OSError):return None


def droits_documentes(proofs):
    """Séparer les maquettes privées des packs libres avec licence identifiée."""
    from image_policy import open_credit_license
    return len(proofs)>=3 and all(
        p.get('droits_verifies') is not False and (
            p['licence'].casefold().strip().startswith(('domaine public','public domain','cc0'))
            or open_credit_license(p['licence'],p.get('licence_url'),p.get('auteur')))
        for p in proofs)
