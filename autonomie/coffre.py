"""Synchronisation externe d'un atelier privé, sans exécuter son contenu."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
from contextlib import nullcontext

DEPOT = 'georgesatinne-design/illyadera-atelier-prive'
URL = f'https://github.com/{DEPOT}.git'
BASE = '.revision-coffre'
MARQUE = '.preparation-privee'
RACINES = ('originaux','anecdotes_state','sorties/validation','sorties/actus_9e_art',
           'sorties/anecdotes_bd','sorties/hebdomadaire','sorties/manga_production',
           'sorties/comics_periodique','manga_history/couvertures_isbn','public_media')
EXT = {'.bin','.json','.png','.mp4','.jpg','.jpeg','.webp','.txt','.srt','.wav','.md'}


def contexte_interdit():
    if not os.getenv('GITHUB_ACTIONS'):
        return False
    return not (os.getenv('GITHUB_REPOSITORY')==DEPOT
                and os.getenv('GITHUB_REF')=='refs/heads/main'
                and os.getenv('GITHUB_EVENT_NAME') in ('schedule','workflow_dispatch')
                and os.getenv('GITHUB_WORKFLOW_REF')==DEPOT+'/.github/workflows/atelier.yml@refs/heads/main')


def controle():
    info = json.loads(subprocess.check_output(['gh','api','--hostname','github.com','repos/'+DEPOT]))
    if not (info['full_name']==DEPOT and info['private'] is True and info['visibility']=='private'
            and not info['fork'] and not info['archived']):
        raise RuntimeError('Destination privée non confirmée')
    # Les permissions utilisateur de l'API peuvent différer des droits du job.
    if not os.getenv('GITHUB_ACTIONS') and not info['permissions']['push']:
        raise RuntimeError('Écriture non autorisée')


def chemin(root, name):
    p = Path(name)
    if (p.is_absolute() or str(p)!=name or not (name.startswith(tuple(r+'/' for r in RACINES)) or name=='sorties/snapshot_bd_verifie.json')
            or (p.suffix.lower() not in EXT and p.name not in {'REVUE.html','DOSSIER_A_VALIDER.zip'}) or any(x.startswith('.') for x in p.parts)):
        raise ValueError('Chemin non admis')
    dest = root/p
    if dest.resolve()!=dest or dest.is_symlink():
        raise ValueError('Lien interdit')
    return dest


def fichier(root, name):
    src = chemin(root,name)
    if not src.is_file() or src.stat().st_size>95_000_000:
        raise ValueError('Ressource absente ou trop volumineuse')
    return src.read_bytes()


def index_actif(root,manifest):
    """Les originaux sans référence active restent dans l'index intégral."""
    import datetime as dt
    import re
    from zoneinfo import ZoneInfo
    cutoff=dt.datetime.now(ZoneInfo('Europe/Paris')).date()-dt.timedelta(days=15)
    references=set()
    archives=set()
    for name in manifest:
        if name.startswith('originaux/') or not name.endswith('.json'):continue
        data=fichier(root,name)
        if name.startswith('sorties/validation/') and name.endswith('/validation.json'):
            report=json.loads(data)
            if report.get('date') and dt.date.fromisoformat(report['date'])<cutoff:
                archives.add(report['dossier']+'/')
                archives.add(str(Path(name).parent)+'/')
        references.update(x.decode() for x in re.findall(rb'[0-9a-f]{64}',data))
    return {name:sha for name,sha in manifest.items()
            if not (name.startswith('originaux/') and name.endswith('.bin') and sha not in references)
            and not (name.endswith(('.png','.mp4','.zip','.wav')) and name.startswith(tuple(archives)))}


def actifs(store,manifest):
    path=store/'actif.json'
    if not path.exists():return manifest
    subset=json.loads(path.read_bytes())
    if not isinstance(subset,dict) or any(k not in manifest or manifest[k]!=v for k,v in subset.items()):
        raise ValueError('Index actif divergent')
    for name in manifest.keys()-subset.keys():
        if not (name.startswith('originaux/') and name.endswith('.bin')
                or name.startswith(('sorties/','public_media/')) and name.endswith(('.png','.mp4','.zip','.wav'))):
            raise ValueError('Métadonnée obligatoire absente')
    return subset


def selection_git(store):
    # Ne jamais accepter de lien ni d'objet hors du dépôt dédié, même hors extraction.
    import re
    tree=subprocess.check_output(['git','-C',str(store),'ls-tree','-rz','HEAD'])
    objects=set()
    for item in tree.split(b'\0'):
        if not item:continue
        info,name=item.split(b'\t',1)
        if not info.startswith(b'100644 blob '):raise ValueError('Objet Git interdit')
        if re.fullmatch(rb'objets/[0-9a-f]{64}',name):objects.add(name[7:].decode())
        elif name not in (b'index.json',b'actif.json',b'.github/workflows/atelier.yml'):
            raise ValueError('Dépôt non dédié')
    manifest=json.loads((store/'index.json').read_bytes())
    if not set(manifest.values())<=objects:raise ValueError('Archive manquante')
    names=set(actifs(store,manifest).values())
    patterns=['/index.json','/actif.json','/.github/',*('/objets/'+sha for sha in sorted(names))]
    subprocess.run(['git','-C',str(store),'sparse-checkout','set','--no-cone','--stdin'],
                   input='\n'.join(patterns)+'\n',text=True,check=True)
    print('OBJETS_ACTIFS',len(names),'TOTAL',len(objects))


def sauvegarde(root, store, *, operationnel=False):
    if (root/MARQUE).is_symlink() or (root/MARQUE).read_bytes()!=b'DIFFUSION INTERDITE\n':
        raise ValueError('Atelier non initialisé')
    dirs = list(RACINES[:-1])
    for rapport in (root/'sorties/validation').glob('*/validation.json'):
        dossier = json.loads(fichier(root,str(rapport.relative_to(root))))['dossier']
        # Un chemin non couvert par l'index rendrait la restauration impossible.
        chemin(root,dossier+'/index.json')
        if dossier.startswith('public_media/'):
            dirs.append(dossier)
    manifest = {}
    for folder in dirs:
        for path in (root/folder).rglob('*'):
            if path.is_symlink():
                raise ValueError('Lien interdit')
            if not path.is_file():
                continue
            name = str(path.relative_to(root))
            data = fichier(root,name)
            sha = hashlib.sha256(data).hexdigest()
            obj = store/'objets'/sha
            obj.parent.mkdir(exist_ok=True)
            if not obj.exists():
                obj.write_bytes(data)
            if obj.read_bytes()!=data:
                raise ValueError('Objet corrompu')
            manifest[name] = sha
    snapshot='sorties/snapshot_bd_verifie.json'
    if (root/snapshot).exists():
        data=fichier(root,snapshot)
        sha=hashlib.sha256(data).hexdigest()
        obj=store/'objets'/sha
        if not obj.exists():obj.write_bytes(data)
        if obj.read_bytes()!=data:raise ValueError('Objet corrompu')
        manifest[snapshot]=sha
    if operationnel:
        previous=json.loads((store/'index.json').read_bytes())
        # L'atelier ne peut ni effacer les archives ni oublier une pièce absente.
        manifest={**previous,**manifest}
    if not any(k.startswith('originaux/') for k in manifest):
        raise ValueError('Aucun original')
    from media_integrite import atomic_bytes
    if operationnel or (store/'actif.json').exists():
        subset=index_actif(root,manifest)
        atomic_bytes(store/'actif.json',json.dumps(subset,sort_keys=True,indent=2).encode())
        delta=set(manifest.values())-set(previous.values()) if operationnel else set()
        print('CHEMINS_ACTIFS',len(subset),'TOTAL',len(manifest),
              'NOUVEAUX_OCTETS_REFERENCES',sum((store/'objets'/sha).stat().st_size for sha in delta))
    atomic_bytes(store/'index.json',json.dumps(manifest,sort_keys=True,indent=2).encode())
    return len(manifest)


def restaure(root, store, *, operationnel=False):
    if (root/MARQUE).exists() or (root/BASE).exists():
        raise ValueError('Restaurer dans une nouvelle extraction du code')
    manifest = json.loads((store/'index.json').read_text())
    for name,sha in manifest.items():
        chemin(root,name)
        if len(sha)!=64 or set(sha)-set('0123456789abcdef'):
            raise ValueError('Empreinte invalide')
    if operationnel:manifest=actifs(store,manifest)
    # Valider tous les objets avant de restaurer le moindre fichier.
    for sha in set(manifest.values()):
        if hashlib.sha256((store/'objets'/sha).read_bytes()).hexdigest()!=sha:
            raise ValueError('Objet corrompu')
    for name,sha in manifest.items():
        target = chemin(root,name)
        target.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=target.parent,delete=False) as tmp:
            tmp.write((store/'objets'/sha).read_bytes())
        os.replace(tmp.name,target)
    (root/MARQUE).write_bytes(b'DIFFUSION INTERDITE\n')
    return len(manifest)


def sync(root, action, *, checkout=None):
    os.umask(0o077)
    if (contexte_interdit() or root.stat().st_mode & 0o077
            or any((p/'.git').is_file() or (p/'.git'/'HEAD').exists() for p in (root,*root.parents)) or (root/BASE).is_symlink()):
        raise RuntimeError('Atelier hors Git 0700 requis')
    controle()
    # Le clone externe au dossier de production vit seulement pendant le job.
    # À la sauvegarde, vérifier la révision distante au lieu de retélécharger le coffre.
    if checkout is not None:
        checkout=Path(checkout).resolve()
        if checkout.is_relative_to(root) or root.is_relative_to(checkout) or checkout.is_symlink():
            raise ValueError('Coffre de travail hors atelier requis')
    partial=checkout is not None
    with (tempfile.TemporaryDirectory() if checkout is None else nullcontext(None)) as tmp:
        store = Path(tmp)/'stock' if checkout is None else checkout
        if checkout is None or action=='restaurer':
            if store.exists():raise ValueError('Coffre de travail déjà présent')
            options=['--filter=blob:none','--sparse'] if partial else []
            subprocess.run(['git','clone','--depth=1',*options,URL,str(store)],check=True)
            if partial:selection_git(store)
        elif not (store/'.git').is_dir():
            raise RuntimeError('Coffre de travail absent')
        def git(*args):
            return subprocess.check_output(['git','-C',str(store),*args],text=True).strip()
        if (any(p.is_symlink() for p in store.rglob('*'))
                or {p.name for p in store.iterdir()}-{'objets','index.json','actif.json','.git','.github'}
                or any(p.is_file() and p.relative_to(store).as_posix()!='.github/workflows/atelier.yml'
                       for p in (store/'.github').rglob('*'))):
            raise RuntimeError('Dépôt non dédié')
        rev = git('rev-parse','HEAD') if git('branch','--list') else ''
        if git('remote','get-url','origin')!=URL:
            raise RuntimeError('Destination Git différente')
        if checkout is not None and action=='sauvegarder':
            remote=git('ls-remote','--exit-code','origin','refs/heads/main').split()[0]
            if remote!=rev:raise RuntimeError('Révision distante différente, reprise requise')
        if os.getenv('GITHUB_ACTIONS'):
            if not rev or git('branch','--show-current')!='main':
                raise RuntimeError('Branche privée inattendue')
            git('push','--dry-run','origin','HEAD:refs/heads/main')
        if action=='restaurer':
            count = restaure(root,store,operationnel=partial)
        else:
            if rev!=((root/BASE).read_text() if (root/BASE).exists() else ''):
                raise RuntimeError('Révision différente, reprise requise')
            count = sauvegarde(root,store,operationnel=partial)
            if partial:
                # Ne jamais indexer une suppression d'objet non extrait.
                names=['index.json','actif.json',*('objets/'+p.name for p in (store/'objets').iterdir())]
                subprocess.run(['git','-C',str(store),'add','--sparse','-f','--pathspec-from-file=-',
                                '--pathspec-file-nul'],input='\0'.join(names).encode(),check=True)
            else:
                git('add','-f','--','index.json','objets',*(['actif.json'] if (store/'actif.json').exists() else []))
            if git('diff','--cached','--name-only'):
                git('commit','-m','Atelier privé sans diffusion')
                controle()
                git('push','origin','HEAD')
                rev = git('rev-parse','HEAD')
        (root/BASE).write_text(rev)
        print(action,count,rev)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action',choices=['sauvegarder','restaurer'])
    parser.add_argument('atelier',type=Path)
    parser.add_argument('--checkout',type=Path)
    args = parser.parse_args()
    sync(args.atelier.resolve(),args.action,checkout=args.checkout)
