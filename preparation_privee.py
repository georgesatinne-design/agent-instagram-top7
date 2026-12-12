"""Conservation locale des sources et préparation sans transport de diffusion."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
from urllib.parse import urlparse

ROOT=Path(__file__).resolve().parent
INCONNU='Droits non renseignés'
_active=False


def active():
    return _active


def ouvrir():
    global _active
    if (os.getenv('GITHUB_ACTIONS') or any((p/'.git').is_file() or (p/'.git'/'HEAD').exists() for p in (ROOT,*ROOT.parents))
            or ROOT.stat().st_mode & 0o077 or Path.cwd().resolve()!=ROOT):
        raise RuntimeError('Copie locale privée hors Git requise, permissions 0700')
    if any(k.startswith('BUFFER_') or k in ('GH_TOKEN','GITHUB_TOKEN') for k in os.environ):
        raise RuntimeError('Retirer les identifiants avant préparation')
    from media_integrite import atomic_bytes
    ignore=ROOT/'.gitignore'
    previous=ignore.read_bytes() if ignore.exists() else b''
    if not previous.endswith(b'*\n'):atomic_bytes(ignore,previous+b'\n*\n')
    atomic_bytes(ROOT/'.preparation-privee',b'DIFFUSION INTERDITE\n')
    os.umask(0o077)
    _active=True


def conserver(data,url,**meta):
    if not active():return None
    from media_integrite import atomic_bytes
    p=urlparse(url)
    if p.scheme!='https' or not p.hostname or p.username or p.password or p.port not in (443,None):
        raise ValueError('Provenance invalide')
    digest=hashlib.sha256(data).hexdigest()
    directory=ROOT/'originaux'/digest[:2]
    directory.mkdir(parents=True,exist_ok=True)
    if not directory.resolve().is_relative_to(ROOT):raise ValueError('Chemin hors copie')
    binary=directory/(digest+'.bin')
    if not binary.exists():atomic_bytes(binary,data)
    if binary.is_symlink() or hashlib.sha256(binary.read_bytes()).hexdigest()!=digest:
        raise ValueError('Original altéré')
    info={**meta,'url':url,'sha256':digest,'octets':len(data),'diffusion':False,
          'decision':'RESERVEE_AU_PROPRIETAIRE'}
    info['licence']=info.get('licence') or INCONNU
    key=hashlib.sha256(json.dumps(info,sort_keys=True).encode()).hexdigest()
    notice=directory/(key+'.json')
    if not notice.exists():
        info['collecte_utc']=dt.datetime.now(dt.timezone.utc).isoformat()
        atomic_bytes(notice,json.dumps(info,ensure_ascii=False,indent=2).encode())
    return digest


def main():
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('mission',choices=['CYCLE','ACTUS','PHOTOS','DOCUMENTS','MANGA','COMICS_HEBDO','COMICS_MENSUEL','BD','ANECDOTE','REEL'])
    args=parser.parse_args()
    ouvrir()
    from autonomie.memoire import Memory
    from autonomie.validation import produce
    from autonomie.controle import agenda
    from autonomie.pilote import perform
    m=Memory()
    if args.mission=='CYCLE':
        from autonomie.pilote import cycle
        from autonomie.validation import cycle as dossiers
        cycle()
        dossiers(Memory())
        return
    if args.mission in ('PHOTOS','DOCUMENTS'):
        result=perform(m,args.mission,8 if args.mission=='PHOTOS' else 4)
        from autonomie.controle import reserve
        inventory=reserve(m.now)
        m.data['objectifs']['PHOTOS']={**inventory,'manquants':max(0,10-inventory['prets'])}
        m.save()
    else:
        dates=[d.date() for k,d,s,_ in agenda(ROOT,m.now,past=0,future=14)
               if k==args.mission and s=='A_PREPARER']
        if not dates:raise SystemExit('Aucun créneau disponible')
        result=produce('ANECDOTE' if args.mission=='REEL' else args.mission,dates[0],m.now)
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':
    import sys
    sys.modules['preparation_privee']=sys.modules[__name__]
    main()
