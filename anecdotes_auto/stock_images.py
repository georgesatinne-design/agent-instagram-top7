"""Prépare chaque jour des sujets déjà illustrables AVANT que Buffer en ait besoin.

Stock de preuves hors publication, dans anecdotes_state. Le classement, les
carrousels déjà présents dans Buffer et les secrets des TOP ne sont pas modifiés.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import datetime as dt
from pathlib import Path

from .catalogue import STATE, bank, read, write
from .run import editorial_eligible
from .recherche_images import resolve_avance, PhotosIndisponibles

STOCK = STATE/'stock_photos_verifiees.json'

def limiter_cache_images(directory=None,*,max_photos=180,max_total_mb=130,protected=()):
    """Empêche une croissance illimitée du cache media dans le dépôt.

    Les PNG publics déjà déposés pour Buffer sont complètement séparés et ne
    sont jamais effacés ici. Les fichiers perdus peuvent être re-téléchargés.
    """
    from .recherche_images import CACHE
    import preparation_privee as prive
    root=Path(directory or CACHE)
    protected={Path(p).resolve() for p in protected}
    imgs=sorted(root.glob('*.jpg'),key=lambda p:(p.resolve() in protected,p.stat().st_mtime if p.exists() else 0))
    total=sum(p.stat().st_size for p in imgs)
    limit=max_total_mb*1024*1024
    count=0
    while imgs and (len(imgs)>max_photos or total>limit):
        older=imgs.pop(0)
        if prive.active() and older.resolve() in protected:break
        size=older.stat().st_size
        proof=older.with_suffix('.json')
        older.unlink(missing_ok=True);proof.unlink(missing_ok=True)
        total-=size;count+=1
    # Le cache de résultats de recherche n'est pas une preuve ni un média public.
    # Conserver les 250 plus récents, pendant 30 jours maximum.
    import time
    cache=sorted((root/'recherches').glob('*.json'),key=lambda p:p.stat().st_mtime,reverse=True)
    for i,p in enumerate(cache):
        if i>=250 or time.time()-p.stat().st_mtime>30*86400:
            p.unlink(missing_ok=True)
    return count


def reprises_archives(now):
    """Ancien repli ayant perdu la panne temporaire. Reprendre uniquement les séries épinglées partielles."""
    from .archives_institutionnelles import CACHE,NEMO_ORIGINALS,commons
    from media_integrite import read_photo_cache
    book=read(STOCK,{})
    result=set()
    if not isinstance(book,dict):return result
    for key,record in book.items():
        if not isinstance(record,dict) or record.get('statut')!='INDISPONIBLE':continue
        if not str(record.get('raison','')).startswith('Scènes approuvées:'):continue
        if key!='little-nemo-reves-journal':continue
        try:elapsed=now-dt.datetime.fromisoformat(record['date_controle'])
        except (KeyError,ValueError,TypeError):continue
        if not dt.timedelta(hours=4)<=elapsed<dt.timedelta(days=7):continue
        found=set()
        for title,sha in NEMO_ORIGINALS.items():
            url=commons(title)
            path=CACHE/(hashlib.sha256(url.encode()).hexdigest()[:24]+'.jpg')
            meta=read_photo_cache(path,path.with_suffix('.json'),expected_notice='https://commons.wikimedia.org/wiki/File:'+title.replace(' ','_'))
            if meta and meta.get('original_sha256')==sha and meta.get('image_url')==url:found.add(sha)
        if len(found)==2:result.add(key)
    return result


def preparer_stock(*,limit=5,now=None,resolver=resolve_avance,reprises=None,autonomes=False):
    now=now or dt.datetime.now(dt.timezone.utc)
    from .recherche_images import reinitialiser_quota
    from .catalogue import CONFIG,independent_proofs
    from .stock_reutilisable import pack,restore,droits_documentes
    import preparation_privee as prive
    if not prive.active():reinitialiser_quota(28)
    book=read(STOCK,{})
    registry=read(STATE/'programmes.json',{})
    if not isinstance(registry,dict) or not all(isinstance(r,dict) for r in registry.values()):
        raise ValueError('Registre des anecdotes invalide, stock inchangé')
    if not isinstance(book,dict):
        raise ValueError('Manifeste photo invalide, stock inchangé')
    invalid=[]
    for key,record in book.items():
        if not isinstance(record,dict) or type(record.get('echecs',0)) is not int or record.get('echecs',0)<0:
            book[key]={'statut':'A_REVALIDER'}
            invalid.append(key)
    used={r.get('fact_id') for r in registry.values() if isinstance(r,dict) and r.get('etat') in
        ('PROGRAMME','EN_ATTENTE','EN_ATTENTE_MAJ','EXPIRE_INCERTAIN')}
    eligible=bank()
    if prive.active():
        from .reserve_privee import disponibles,besoins
        eligible=list(disponibles(eligible,used))
    else:
        eligible=[f for f in eligible if editorial_eligible(f) and f['id'] not in used]
        valid_ids={f['id'] for f in eligible}
        book={k:v for k,v in book.items() if k in valid_ids}
    from .catalogue import ROOT
    scenarios=(read(ROOT/'photos_scenes.json',{}) or {}).get('scenarios',{})
    fingerprints={k:hashlib.sha256(json.dumps(v,sort_keys=True).encode()).hexdigest()
                  for k,v in scenarios.items()}
    from .archives_institutionnelles import galerie
    for f in eligible:
        if galerie(f):
            fingerprints[f['id']]=hashlib.sha256(('galerie-v1:'+f['url_source']).encode()).hexdigest()
    from collections import Counter
    deferred=Counter()
    pending=[];ready_count=0;expiring=0
    for f in eligible:
        rec=book.get(f['id'],{})
        if rec.get('scenario_sha256')!=fingerprints.get(f['id']):
            book[f['id']]=rec={'statut':'A_REVALIDER'}
        try:
            age=now-dt.datetime.fromisoformat(rec['date_controle'])
        except (ValueError,KeyError,TypeError):age=dt.timedelta(days=1000)
        # A successful set lives in the shared image-cache; refresh on new week.
        if rec.get('statut')=='PRET' and dt.timedelta(0)<=age<dt.timedelta(days=CONFIG.get('stock_validite_jours',21)) and restore(f,STATE,rec,now=now):
            if prive.active() and not droits_documentes([m['preuve'] for m in rec['medias']]):
                deferred['revue_droits']+=1
                continue
            ready_count+=1
            if prive.active() and age>=dt.timedelta(days=CONFIG.get('stock_validite_jours',21)-1):
                expiring+=1
            continue
        if reprises is not None:
            if f['id'] in reprises:pending.append(f)
            else:deferred['hors_reprise']+=1
            continue
        if rec.get('statut')=='INDISPONIBLE' and dt.timedelta(0)<=age<dt.timedelta(days=min(7,2**min(int(rec.get('echecs',0)),3))):
            deferred['apres_echec']+=1
            continue
        if rec.get('statut')=='A_REPORTER' and dt.timedelta(0)<=age<dt.timedelta(hours=4):
            deferred['budget_ou_service']+=1
            continue
        pending.append(f)
    # Priority to facts already scenarized / and those with broad public-domain corpus.
    from .qualite_editoriale import score
    from .catalogue import topic
    from .archives_institutionnelles import FACTS as archive_ids
    # La qualité reste un filtre d'éligibilité ; essayer d'abord les corpus
    # documentaires identifiés plutôt que des photos hypothétiques.
    # Le quota doit servir aux dossiers réalisables avant les recherches générales.
    # Les tentatives précédemment échouées repassent après les sujets inexplorés.
    def priority(f):
        key=f['id']
        record=book.get(key,{})
        failed=record.get('statut') in ('INDISPONIBLE','A_REPORTER')
        scenario=scenarios.get(key)
        planned=bool(galerie(f)) or (isinstance(scenario,dict) and len(scenario.get('visuels') or [])>=3)
        return (failed, key not in archive_ids and not bool(galerie(f)), not planned, not independent_proofs(f),
                str(record.get('date_controle') or '') if failed else '', -score(f),key)
    pending.sort(key=priority)
    # Un premier tour par univers avant de réessayer un deuxième sujet du même univers.
    first=[]; rest=[]; seen_topics=set()
    for f in pending:
        key=topic(f)
        (rest if key in seen_topics else first).append(f)
        seen_topics.add(key)
    pending=first+rest
    attempts=[]
    target=CONFIG.get('stock_cible',10)
    if prive.active():target+=besoins(now)
    creations=[]
    if autonomes:
        if not prive.active():raise ValueError('Atelier privé requis')
        pending=[f for f in pending if independent_proofs(f)]
    for f in pending[:max(0,int(limit))]:
        if ready_count>=target+expiring and not autonomes:break
        try:
            files,proofs=resolver(f)
            if len(files)<3 or not all(isinstance(p,dict) and type(p.get('page')) is int for p in proofs) or len({p['page'] for p in proofs})<3:
                raise PhotosIndisponibles('Moins de 3 scènes photographiques')
            packed=pack(f,files,proofs,STATE)
            if packed is None:raise PhotosIndisponibles('Fichiers ou preuves du stock non vérifiables')
            # Vérifier le vrai rendu, sans publication ni réservation Buffer.
            import tempfile
            from .visuels import render
            from media_integrite import verify_pages
            with tempfile.TemporaryDirectory() as td:
                pages=render(f,td,photos=files,scenes=proofs)
                verify_pages(td,pages,count=5)
                if independent_proofs(f):
                    from .reserve_privee import conserver
                    record=dict(packed,statut='PRET',date_controle=now.isoformat())
                    if conserver(f,td,pages,record,STATE,now):creations.append(f['id'])
            book[f['id']]={'statut':'PRET','date_controle':now.isoformat(),
                           'photos':len(proofs),'pages_illustrees':[p.get('page') for p in proofs],**packed}
            if not prive.active() or droits_documentes(proofs):ready_count+=1
            attempts.append({'fait':f['id'],'statut':'PRET','photos':len(proofs)})
        except (PhotosIndisponibles,ValueError,KeyError,OSError) as exc:
            waiting='Budget de recherches atteint' in str(exc) or 'ReadTimeout' in str(exc) or 'temporairement indisponible' in str(exc)
            book[f['id']]={'statut':'A_REPORTER' if waiting else 'INDISPONIBLE',
                           'date_controle':now.isoformat(),'raison':str(exc)[:400],
                           'echecs':0 if waiting else min(4,int(book.get(f['id'],{}).get('echecs',0))+1)}
            attempts.append({'fait':f['id'],'statut':book[f['id']]['statut'],'raison':str(exc)[:700]})
        book[f['id']]['scenario_sha256']=fingerprints.get(f['id'])
        # Persistence after each attempt, even if a subsequent API times out.
        write(STOCK,book)
    write(STOCK,book)
    protected=set()
    for f in eligible:
        rec=book.get(f['id'],{})
        if rec.get('statut')!='PRET':continue
        try:
            age=now-dt.datetime.fromisoformat(rec['date_controle'])
        except (ValueError,KeyError,TypeError):continue
        if not dt.timedelta(0)<=age<dt.timedelta(days=CONFIG.get('stock_validite_jours',21)):continue
        restored=restore(f,STATE,rec,now=now)
        if restored:
            protected.update(restored[0])
    purges=0 if prive.active() else limiter_cache_images(protected=protected)
    # Le nettoyage ne doit pas laisser de faux stock prêt.
    for f in eligible:
        rec=book.get(f['id'],{})
        if rec.get('statut')=='PRET':
            try:age=now-dt.datetime.fromisoformat(rec['date_controle'])
            except (ValueError,KeyError,TypeError):age=None
            if age is None or not dt.timedelta(0)<=age<dt.timedelta(days=CONFIG.get('stock_validite_jours',21)) or not restore(f,STATE,rec,now=now):
                rec['statut']='A_REVALIDER'
    write(STOCK,book)
    last=read(STATE/'collecte_rapport.json',{})
    funnel=last.get('parcours') if isinstance(last,dict) else None
    ids=funnel.get('retenus') if isinstance(funnel,dict) else None
    initial_ids={k for k in ids if isinstance(k,str)} if isinstance(ids,list) else set()
    ready={k:r for k,r in book.items() if r.get('statut')=='PRET'}
    usable=sum(len(r.get('medias',[])) for r in ready.values())
    failures=Counter()
    for attempt in attempts:
        if attempt['statut']=='PRET':continue
        reason=attempt.get('raison','').lower()
        reason_code=next((label for token,label in (
            ('budget de recherches','budget'),('réutilisation','droits'),('licence','droits'),
            ('timeout','delai'),('httperror','http'),('introuvable','pertinence'),
            ('non vérifiables','integrite'),('sans plan','scenario')) if token in reason),'autre')
        failures[reason_code]+=1
    ready_count=sum(book.get(f['id'],{}).get('statut')=='PRET' and
                    (not prive.active() or droits_documentes([m['preuve'] for m in book[f['id']]['medias']]))
                    for f in eligible)
    from .catalogue import curated_proofs
    report={'creations_inedites':creations,'parcours':{'dossiers_differes':dict(deferred),'echecs_tentatives':dict(failures),
              'images_utilisables_en_stock':usable,'dossiers_restaures':len(ready),
              'dossiers_du_dernier_lot':sorted(initial_ids & set(ready)),
              'images_du_dernier_lot':sum(len(ready[k].get('medias',[])) for k in initial_ids & set(ready))},
      'entrees_invalides':invalid,'date':now.isoformat(),'fichiers_cache_purges':purges,
      'nouveaux_recoupes_editorialement':sum(curated_proofs(f) for f in eligible),
      'nouveaux_decouverts_automatiquement':sum(independent_proofs(f) for f in eligible),
      'nouveaux_automatiques_prets':sum(independent_proofs(f) and book.get(f['id'],{}).get('statut')=='PRET' for f in eligible),
      'nouveaux_recoupes_photos_pretes':sum(curated_proofs(f) and book.get(f['id'],{}).get('statut')=='PRET' for f in eligible),'nombre_en_banque':len(eligible),
      'prets_en_stock':ready_count,'stock_cible':target,
      'tentatives':attempts}
    write(STATE/'stock_photos_rapport.json',report)
    return report

def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('--limit',type=int,default=5)
    args=cli.parse_args()
    report=preparer_stock(limit=args.limit)
    print('Photothèque :',report['prets_en_stock'],'faits prêts ; tentatives:',len(report['tentatives']))
    for t in report['tentatives']:print(t['fait'],t['statut'])

if __name__=='__main__':main()
