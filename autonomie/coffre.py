"""Synchronisation externe d'un atelier privé, sans exécuter son contenu."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

DEPOT = 'georgesatinne-design/illyadera-atelier-prive'
URL = f'https://github.com/{DEPOT}.git'
BASE = '.revision-coffre'
MARQUE = '.preparation-privee'
RACINES = ('originaux','anecdotes_state','sorties/validation','sorties/actus_9e_art',
           'sorties/anecdotes_bd','sorties/hebdomadaire','sorties/manga_production',
           'sorties/comics_periodique','public_media')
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


def sauvegarde(root, store):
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
    if not any(k.startswith('originaux/') for k in manifest):
        raise ValueError('Aucun original')
    from media_integrite import atomic_bytes
    atomic_bytes(store/'index.json',json.dumps(manifest,sort_keys=True,indent=2).encode())
    return len(manifest)


def restaure(root, store):
    if (root/MARQUE).exists() or (root/BASE).exists():
        raise ValueError('Restaurer dans une nouvelle extraction du code')
    manifest = json.loads((store/'index.json').read_text())
    for name,sha in manifest.items():
        chemin(root,name)
        if len(sha)!=64 or set(sha)-set('0123456789abcdef'):
            raise ValueError('Empreinte invalide')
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


def sync(root, action):
    os.umask(0o077)
    if (contexte_interdit() or root.stat().st_mode & 0o077
            or any((p/'.git').is_file() or (p/'.git'/'HEAD').exists() for p in (root,*root.parents)) or (root/BASE).is_symlink()):
        raise RuntimeError('Atelier hors Git 0700 requis')
    controle()
    with tempfile.TemporaryDirectory() as tmp:
        store = Path(tmp)/'stock'
        subprocess.run(['git','clone','--depth=1',URL,str(store)],check=True)
        def git(*args):
            return subprocess.check_output(['git','-C',str(store),*args],text=True).strip()
        if (any(p.is_symlink() for p in store.rglob('*'))
                or {p.name for p in store.iterdir()}-{'objets','index.json','.git','.github'}
                or any(p.is_file() and p.relative_to(store).as_posix()!='.github/workflows/atelier.yml'
                       for p in (store/'.github').rglob('*'))):
            raise RuntimeError('Dépôt non dédié')
        rev = git('rev-parse','HEAD') if git('branch','--list') else ''
        if os.getenv('GITHUB_ACTIONS'):
            if not rev or git('branch','--show-current')!='main':
                raise RuntimeError('Branche privée inattendue')
            git('push','--dry-run','origin','HEAD:refs/heads/main')
        if action=='restaurer':
            count = restaure(root,store)
        else:
            if rev!=((root/BASE).read_text() if (root/BASE).exists() else ''):
                raise RuntimeError('Révision différente, reprise requise')
            count = sauvegarde(root,store)
            git('add','-f','--','index.json','objets')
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
    args = parser.parse_args()
    sync(args.atelier.resolve(),args.action)
