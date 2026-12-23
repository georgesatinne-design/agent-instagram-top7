"""Conserver une création inédite hors du calendrier, sans réservation de créneau."""
import hashlib
import json
from pathlib import Path
import preparation_privee as prive
from media_integrite import atomic_bytes,verify_pages
from .catalogue import independent_proofs,fingerprint
from .stock_reutilisable import restore


def conserver(fact,folder,pages,record,state,now):
    if not prive.active() or not independent_proofs(fact):return False
    if not restore(fact,state,record,now=now):raise ValueError('Preuves visuelles absentes')
    from .visuels import caption
    from protection_instagram import verifier,historique
    import re
    out=prive.ROOT/'sorties/anecdotes_bd/reserve'/fact['id']
    manifest=out/'creation.json'
    if manifest.exists():
        saved=json.loads(manifest.read_text())
        if saved['empreinte']!=fingerprint(fact):raise ValueError('Révision documentaire différente')
        for name,value in saved['pages'].items():
            if Path(name).name!=name or hashlib.sha256((out/name).read_bytes()).hexdigest()!=value:
                raise ValueError('Composition en réserve altérée')
        return False
    files=verify_pages(Path(folder),pages,count=5)
    text=caption(fact,day=None)
    analysis=verifier(text,files,historique(prive.ROOT,'',fact['id']),kind='ANECDOTE',subject=fact['id'],
                      topics=[re.sub(r'[^\w]','',fact['topic'])])
    out.mkdir(parents=True,exist_ok=True)
    hashes={}
    for file in files:
        data=file.read_bytes()
        hashes[file.name]=hashlib.sha256(data).hexdigest()
        atomic_bytes(out/file.name,data)
    result=dict(fait=fact,stock=record,empreinte=fingerprint(fact),pages=hashes,legende=text,
                controle=analysis,date=now.isoformat(),diffusion=False,creneau=None)
    atomic_bytes(manifest,json.dumps(result,ensure_ascii=False,indent=2).encode())
    return True


def completer(now):
    """Un nouveau sujet prouvé conserve une place même si le stock courant est plein."""
    if not prive.active():return []
    from .stock_images import preparer_stock
    from .catalogue import bank,STATE
    from .run import editorial_eligible
    if not any(independent_proofs(f) and editorial_eligible(f) and not restore(f,STATE,now=now)
               for f in bank()):return []
    return preparer_stock(limit=1,now=now,autonomes=True)['creations_inedites']


def reprendre(now):
    """Reconnecter uniquement les créations vérifiables. Jamais de nouvelle date de preuve."""
    from .catalogue import STATE,read,write,valid_fact
    from .politique_editoriale import accepte
    if not prive.active():return []
    file=STATE/'decouvertes.json'
    stock=STATE/'stock_photos_verifiees.json'
    data=read(file,{'faits':[]})
    photos=read(stock,{})
    known={f['id']:f for f in data['faits']}
    reused=[]
    for path in sorted((prive.ROOT/'sorties/anecdotes_bd/reserve').glob('*/creation.json')):
        item=json.loads(path.read_text())
        fact=item['fait']
        key=path.parent.name
        if (item.get('diffusion') is not False or item.get('creneau') is not None
            or not valid_fact(fact) or not accepte(fact) or not independent_proofs(fact)
            or fact['id']!=key or fingerprint(fact)!=item.get('empreinte')):continue
        if key in known and fingerprint(known[key])!=item['empreinte']:continue
        hashes=item['pages']
        if len(hashes)!=5 or any(Path(n).name!=n or not n.endswith('.png') for n in hashes):continue
        if any(not (path.parent/n).is_file() or hashlib.sha256((path.parent/n).read_bytes()).hexdigest()!=h
               for n,h in hashes.items()):continue
        if key not in known:
            data['faits'].append(fact)
            known[key]=fact
            write(file,data)
        if not restore(fact,STATE,photos.get(key,{}),now=now) and restore(fact,STATE,item['stock'],now=now):
            photos[key]=item['stock']
            write(stock,photos)
        reused.append(key)
    return reused


def disponibles(facts,used,*,root=None):
    """Réserver un fait dès sa préparation, indépendamment de toute publication."""
    from .catalogue import curated_proofs
    from .run import editorial_eligible
    from protection_instagram import REFUS
    occupied=set(used)|{REFUS}
    seen=set()
    for path in ((root if root is not None else prive.ROOT)/'sorties/validation').glob('*/validation.json'):
        row=json.loads(path.read_bytes())
        if row.get('sujet'):occupied.add(row['sujet'])
        if row.get('empreinte_fait'):seen.add(row['empreinte_fait'])
    facts=list(facts)
    seen.update(fingerprint(f) for f in facts if f['id'] in occupied)
    for fact in facts:
        if fact['id'] in occupied or not editorial_eligible(fact):continue
        if not (independent_proofs(fact) or curated_proofs(fact)):continue
        key=fingerprint(fact)
        if key in seen:continue
        seen.add(key)
        yield fact


def besoins(now):
    """Places à remplacer pendant les huit prochains jours, hors dossiers déjà préparés."""
    from autonomie.controle import agenda
    return sum(kind=='ANECDOTE' and state=='A_PREPARER'
               and not (prive.ROOT/'sorties/validation'/due.date().isoformat()/'validation.json').is_file()
               for kind,due,state,_ in agenda(prive.ROOT,now,past=0,future=7))
