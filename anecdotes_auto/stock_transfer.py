"""Transport de la réserve de test entre exécutions, jamais du journal Buffer.

Le cache est une optimisation jetable, pas une source de vérité. Les preuves
sont revalidées contre le catalogue et les réservations du checkout courant.
"""
from pathlib import Path
import argparse
import datetime as dt
import json
import shutil
import tempfile

from media_integrite import atomic_bytes
from .catalogue import STATE, read, write, fingerprint
from .stock_images import eligible_stock,engine_version
from .stock_reutilisable import restore_fresh
from .catalogues_archives import PARTIAL,restore_partial

BOOK='stock_photos_verifiees.json'
ATTEMPTS='tentatives_stock.json'
MAX_ATTEMPTS=200
MAX_BYTES=130*1024*1024
MAX_SETS=10
MEDIA_ROOTS={'photos_authentiques','images_recherche_v7'}

def media_path(root,name):
    if not isinstance(name,str) or '\\' in name:raise ValueError('Chemin de réserve invalide')
    parts=name.split('/')
    if len(parts)<2 or parts[0] not in MEDIA_ROOTS or any(x in ('','.','..') for x in parts):
        raise ValueError('Chemin de réserve invalide')
    path=root.joinpath(*parts)
    if path.suffix!='.jpg' or not path.resolve().is_relative_to(root.resolve()):
        raise ValueError('Chemin de réserve invalide')
    if any(p.is_symlink() for p in (path,*path.parents) if p!=root.parent):
        raise ValueError('Lien symbolique interdit')
    return path

def checked_files(root,record,*,minimum=3):
    rows=record['medias']
    if not isinstance(rows,list) or not minimum<=len(rows)<=5:raise ValueError('Jeu de médias invalide')
    files={}
    for row in rows:
        path=media_path(root,row['fichier'])
        for p in (path,path.with_suffix('.json')):
            if p.is_symlink() or not p.is_file() or p.stat().st_size>12_000_000:
                raise ValueError('Fichier de réserve invalide')
            files[p.relative_to(root)]=p.read_bytes()
    return files

def valid_attempt(record,fact,now):
    """Only carry bounded, recent failure metadata for the exact current fact."""
    try:
        if record['statut'] not in ('INDISPONIBLE','A_REPORTER'):return False
        if record['empreinte_fait']!=fingerprint(fact):return False
        if record.get('moteur','multi-sources-v7')!=engine_version(fact):return False
        when=dt.datetime.fromisoformat(record['date_controle'])
        count=record['echecs']
        return type(count) is int and 0<=count<=4 and dt.timedelta(0)<=now-when<dt.timedelta(days=7)
    except (KeyError,ValueError,TypeError,AttributeError):return False

def attempt_projection(record,fact):
    return {'statut':record['statut'],'date_controle':record['date_controle'],
            'echecs':record['echecs'],'empreinte_fait':fingerprint(fact),'moteur':engine_version(fact)}

def export_bundle(bundle,*,state=STATE,now=None,facts=None):
    state=Path(state).resolve();bundle=Path(bundle).resolve()
    if state==bundle or state.is_relative_to(bundle) or bundle.is_relative_to(state):
        raise ValueError('Réserve et cache doivent être séparés')
    now=now or dt.datetime.now(dt.timezone.utc)
    book=read(state/BOOK,{}) or {};registry=read(state/'programmes.json',{}) or {}
    kept={};files={};total=0;attempts={};partial_kept={}
    partials=read(state/PARTIAL,{}) or {}
    for fact in eligible_stock(book,registry,facts):
        record=book.get(fact['id'],{})
        if not restore_fresh(fact,state,now,record):
            if len(attempts)<MAX_ATTEMPTS and valid_attempt(record,fact,now):
                attempts[fact['id']]=attempt_projection(record,fact)
            continue
        try:new=checked_files(state,record)
        except (OSError,ValueError,TypeError,KeyError):continue
        if any(k in files and files[k]!=v for k,v in new.items()):continue
        extra=sum(len(v) for k,v in new.items() if k not in files)
        if total+extra>MAX_BYTES or len(kept)>=MAX_SETS:continue
        total+=extra;files.update(new);kept[fact['id']]=record
    for fact in eligible_stock(book,registry,facts):
        fid=fact['id'];record=partials.get(fid,{})
        if fid in kept or len(partial_kept)>=10 or not restore_partial(fact,state,now,record):continue
        try:new=checked_files(state,record,minimum=1)
        except (OSError,ValueError,TypeError,KeyError):continue
        if any(k in files and files[k]!=v for k,v in new.items()):continue
        extra=sum(len(v) for k,v in new.items() if k not in files)
        if total+extra>MAX_BYTES:continue
        total+=extra;files.update(new);partial_kept[fid]=record
    bundle.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=bundle.parent) as temp:
        staging=Path(temp)/'bundle'
        for path,data in files.items():atomic_bytes(staging/path,data)
        write(staging/BOOK,kept)
        write(staging/ATTEMPTS,attempts)
        write(staging/PARTIAL,partial_kept)
        if bundle.exists():shutil.rmtree(bundle)
        staging.replace(bundle)
    return {'exportes':len(kept),'octets_medias':total,'tentatives_exportees':len(attempts),'partiels_exportes':len(partial_kept)}

def import_bundle(bundle,*,state=STATE,now=None,facts=None):
    state=Path(state).resolve();bundle=Path(bundle).resolve()
    if state==bundle or state.is_relative_to(bundle) or bundle.is_relative_to(state):
        raise ValueError('Réserve et cache doivent être séparés')
    now=now or dt.datetime.now(dt.timezone.utc)
    manifest=bundle/BOOK
    if not manifest.is_file():return {'importes':0,'refuses':0}
    if manifest.is_symlink() or manifest.stat().st_size>1_000_000:raise ValueError('Manifeste cache invalide')
    incoming=read(manifest)
    if not isinstance(incoming,dict) or len(incoming)>MAX_SETS:raise ValueError('Manifeste cache invalide')
    book=read(state/BOOK,{}) or {};registry=read(state/'programmes.json',{}) or {}
    eligible={f['id']:f for f in eligible_stock(book,registry,facts)}
    imported=0;refused=0;total=0
    for fid,record in incoming.items():
        fact=eligible.get(fid)
        if fact is None:refused+=1;continue
        if restore_fresh(fact,state,now,book.get(fid,{})):continue
        try:
            files=checked_files(bundle,record)
            total+=sum(map(len,files.values()))
            if total>MAX_BYTES:raise ValueError('Budget cache dépassé')
            if not restore_fresh(fact,bundle,now,record):raise ValueError('Preuves cache non vérifiables')
            targets={}
            for path,data in files.items():
                target=media_path(state,path.with_suffix('.jpg').as_posix()).with_suffix(path.suffix)
                if target.is_symlink() or (target.exists() and target.read_bytes()!=data):
                    raise ValueError('Conflit avec un média du checkout')
                targets[target]=data
            for target,data in targets.items():
                if not target.exists():atomic_bytes(target,data)
            if not restore_fresh(fact,state,now,record):raise ValueError('Restauration non vérifiable')
            book[fid]=record;imported+=1
        except (OSError,ValueError,TypeError,KeyError,AttributeError):refused+=1
    partial_path=bundle/PARTIAL;partial_count=0
    local_partials=read(state/PARTIAL,{}) or {}
    if partial_path.is_file() and not partial_path.is_symlink() and partial_path.stat().st_size<=1_000_000:
        candidates=read(partial_path,{})
        if isinstance(candidates,dict) and len(candidates)<=10:
            for fid,record in candidates.items():
                fact=eligible.get(fid)
                if fact is None or restore_fresh(fact,state,now,book.get(fid,{})):continue
                try:
                    if not restore_partial(fact,bundle,now,record):continue
                    local=local_partials.get(fid,{})
                    if restore_partial(fact,state,now,local) and len(local['medias'])>=len(record['medias']):continue
                    files=checked_files(bundle,record,minimum=1)
                    total+=sum(map(len,files.values()))
                    if total>MAX_BYTES:break
                    targets={}
                    for path,data in files.items():
                        target=media_path(state,path.with_suffix('.jpg').as_posix()).with_suffix(path.suffix)
                        if target.is_symlink() or (target.exists() and target.read_bytes()!=data):
                            raise ValueError('Conflit média partiel')
                        targets[target]=data
                    for target,data in targets.items():
                        if not target.exists():atomic_bytes(target,data)
                    if restore_partial(fact,state,now,record):
                        local_partials[fid]=record;partial_count+=1
                except (OSError,ValueError,TypeError,KeyError,AttributeError):continue
    if partial_count:write(state/PARTIAL,local_partials)
    attempts_path=bundle/ATTEMPTS
    carried=0
    if attempts_path.is_file() and not attempts_path.is_symlink() and attempts_path.stat().st_size<=1_000_000:
        attempts=read(attempts_path,{})
        if isinstance(attempts,dict) and len(attempts)<=MAX_ATTEMPTS:
            for fid,record in attempts.items():
                fact=eligible.get(fid)
                if fact is None or not valid_attempt(record,fact,now):continue
                local=book.get(fid,{})
                if local.get('statut')=='PRET':continue
                try:
                    if dt.datetime.fromisoformat(local['date_controle'])>=dt.datetime.fromisoformat(record['date_controle']):continue
                except (KeyError,ValueError,TypeError):pass
                book[fid]=attempt_projection(record,fact);carried+=1
    if imported or carried:write(state/BOOK,book)
    return {'importes':imported,'refuses':refused,'tentatives_importees':carried,'partiels_importes':partial_count}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['import','export'])
    parser.add_argument('bundle',type=Path)
    args=parser.parse_args()
    action=import_bundle if args.action=='import' else export_bundle
    print(json.dumps(action(args.bundle),ensure_ascii=False))

if __name__=='__main__':main()
