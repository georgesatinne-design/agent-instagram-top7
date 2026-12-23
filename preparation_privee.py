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
    from autonomie.coffre import contexte_interdit
    if (contexte_interdit() or any((p/'.git').is_file() or (p/'.git'/'HEAD').exists() for p in (ROOT,*ROOT.parents))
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


def relier(memory):
    """Réutiliser les liens éditoriaux des pages archivées, sans les ériger en preuves."""
    import re
    from bs4 import BeautifulSoup
    from anecdotes_auto.catalogue import normalized
    from autonomie.memoire import valid,age,safe
    from anecdotes_auto.decouverte import documentary_link,editorial_priority
    if not active():raise RuntimeError('Atelier privé requis')
    visited=set(memory.ranked_leads('DOCUMENTS',168))
    dossier=ROOT/'anecdotes_state'/'collecte_directe_etat.json'
    if dossier.exists():visited.update(json.loads(dossier.read_bytes()).get('visites',{}))
    found={}
    for path in sorted((ROOT/'originaux').glob('*/*.json'),key=lambda p:p.stat().st_mtime,reverse=True)[:150]:
        row=json.loads(path.read_bytes())
        if row.get('nature') not in ('source_documentaire','source_actualites'):continue
        origin=row.get('url')
        if not safe(origin) or age(memory.now,row.get('collecte_utc'))>168:continue
        key=row.get('sha256','')
        if len(key)!=64 or not all(c in '0123456789abcdef' for c in key):continue
        file=path.parent/(key+'.bin')
        if not file.is_file() or file.stat().st_size>3_000_000:continue
        raw=file.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=key:continue
        if b'<html' not in raw.lower():continue
        soup=BeautifulSoup(raw,'html.parser')
        for a in soup.select('article a[href], main a[href], .single_page_content a[href], .actu-content a[href], p a[href]')[:80]:
            url=documentary_link(origin,a['href'])
            if url in visited or not valid('DOCUMENTS',url) or url==origin or urlparse(url).path in ('','/'):continue
            label=(a.parent if a.parent.name=='p' else a).get_text(' ',strip=True)[:400]
            if len(urlparse(url).path)<12 or len(label)<10:continue
            text=normalized(label+' '+urlparse(url).path.replace('-',' '))
            if not re.search(r'\b(bd|bande dessinee|comics?|mangas?|cartoonist|comic strip|mangaka|dessinateur)\b',text):continue
            if re.search(r'\b(noel|atelier jeunesse|inscriptions?|tarifs?|boutique)\b',text):continue
            score=editorial_priority(label,url)
            if score<2:continue
            if url not in found or found[url][0]<score:found[url]=(score,origin)
    for url,(score,origin) in sorted(found.items(),key=lambda x:-x[1][0])[:16]:
        memory.remember('DOCUMENTS',url,origin,score)
    return min(len(found),16)


def main():
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('mission',choices=['REPRISE','CYCLE','ACTUS','PHOTOS','DOCUMENTS','MANGA','COMICS_HEBDO','BD','ANECDOTE'])
    args=parser.parse_args()
    ouvrir()
    from autonomie.memoire import Memory
    from autonomie.validation import produce
    from autonomie.controle import agenda
    from autonomie.pilote import perform
    m=Memory()
    from autonomie.reprise_privee import reprendre
    from autonomie.livraison import superviser
    if args.mission=='CYCLE':
        from autonomie.suivi import debut,cloture
        from autonomie.pilote import cycle
        from autonomie.validation import cycle as dossiers
        from anecdotes_auto.recherche_images import reinitialiser_quota
        campagne=debut(ROOT,m.now)
        reinitialiser_quota(28)
        interrompu=True
        bilan={}
        try:
            from autonomie.validation import aware
            reprendre(m,depuis=aware(m.now).date()-dt.timedelta(days=2))
            try:
                if campagne:
                    if relier(m):m.save()
                    cycle()
            finally:
                # Ne pas consommer la fenêtre des dossiers si une source tombe.
                dossiers(Memory(),limit=3,seconds=540)
            # Second passage : dossiers prioritaires puis reconstitution de la réserve.
            if not campagne:
                cycle(reserve_only=True)
            interrompu=False
        finally:
            suivi=Memory()
            try:
                bilan=superviser(suivi,ROOT,epreuves=False)
            finally:
                cloture(ROOT,suivi,m.now,bilan,interrompu=interrompu or not bilan)
        return
    reprendre(m)
    if args.mission=='REPRISE':
        superviser(m,ROOT)
        return
    if args.mission=='DOCUMENTS' and relier(m):m.save()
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
        result=produce(args.mission,dates[0],m.now)
    reprendre(Memory())
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':
    import sys
    sys.modules['preparation_privee']=sys.modules[__name__]
    main()
