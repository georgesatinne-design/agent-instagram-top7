"""Un stock prêt désigne un jeu d'images utilisable, pas un simple statut."""
from pathlib import Path
import hashlib
import datetime as dt
from .catalogue import CONFIG,read,fingerprint
from media_integrite import read_photo_cache
from .photos_reelles import _phash

def pack(fact,files,proofs,state,*,minimum=3):
    """Le manifeste et les preuves locales doivent décrire les mêmes médias."""
    state=Path(state).resolve()
    if len(files)!=len(proofs) or not minimum<=len(files)<=5:return None
    rows=[];pages=set();origins=set();notices=set();hashes=[]
    try:
        for file,proof in zip(files,proofs):
            p=Path(file).resolve()
            if not p.is_relative_to(state) or not p.is_file():return None
            if proof.get('fact_id')!=fact['id'] or not proof.get('pertinence') or proof.get('illustration_IA') is True:return None
            page=proof.get('page');notice=proof.get('url_commons')
            origin=proof.get('famille_source') or notice
            if type(page) is not int or page not in (1,2,3,4,5) or page in pages:return None
            if not isinstance(notice,str) or not notice or notice in notices or not isinstance(origin,str) or not origin or origin in origins:return None
            meta=read_photo_cache(p,p.with_suffix('.json'),expected_notice=notice)
            if not meta:return None
            for key in ('sha256','licence','licence_url','auteur','credit','image_url','titre_commons'):
                if meta.get(key)!=proof.get(key):return None
            if hashlib.sha256(p.read_bytes()).hexdigest()!=proof.get('sha256'):return None
            perceptual=_phash(p)
            if any((perceptual^h).bit_count()<=4 for h in hashes):return None
            pages.add(page);origins.add(origin);notices.add(notice);hashes.append(perceptual)
            rows.append({'fichier':p.relative_to(state).as_posix(),'preuve':proof})
        if 1 not in pages or len({x['preuve']['sha256'] for x in rows})!=len(rows):return None
        return {'empreinte_fait':fingerprint(fact),'medias':rows}
    except (OSError,ValueError,TypeError,KeyError,AttributeError):return None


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
