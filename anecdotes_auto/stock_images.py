"""Prépare chaque jour des sujets déjà illustrables AVANT que Buffer en ait besoin.

Stock de preuves hors publication, dans anecdotes_state. Le classement, les
carrousels déjà présents dans Buffer et les secrets des TOP ne sont pas modifiés.
"""
from __future__ import annotations
import argparse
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
    root=Path(directory or CACHE)
    imgs=sorted(root.glob('*.jpg'),key=lambda p:p.stat().st_mtime if p.exists() else 0)
    total=sum(p.stat().st_size for p in imgs)
    limit=max_total_mb*1024*1024
    protected={Path(p).resolve() for p in protected}
    removable=[p for p in imgs if p.resolve() not in protected]
    count=0
    while removable and (len(imgs)-count>max_photos or total>limit):
        older=removable.pop(0)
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


def eligible_stock(book,registry,facts=None):
    """Même sélection pour production et inventaire de contrôle."""
    from .catalogue import fingerprint
    facts=bank() if facts is None else facts
    reserved=[r for r in registry.values() if isinstance(r,dict) and (r.get('intention_envoi') or r.get('etat') in
        ('PROGRAMME','EN_ATTENTE','EN_ATTENTE_MAJ','EXPIRE_INCERTAIN','SUPPLANTE_PAR_ACTUS','LIBERATION_EN_COURS','LIBERATION_A_VERIFIER'))]
    used={r.get('fact_id') for r in reserved}
    used.update(r.get('ancien_fact_id') for r in registry.values() if isinstance(r,dict))
    seen={r.get('empreinte_fait') for r in reserved}
    seen.update(fingerprint(f) for f in facts if f['id'] in used)
    eligible=[]
    # Prefer an existing qualified set when two aliases describe the same fact.
    for f in sorted(facts,key=lambda f:(book.get(f['id'],{}).get('statut')!='PRET',f['id'])):
        if f['id'] in used or not editorial_eligible(f) or fingerprint(f) in seen:continue
        seen.add(fingerprint(f));eligible.append(f)
    return eligible


def stock_snapshot(*,now=None,state=None,facts=None):
    """Inventaire réellement vérifié, sans réseau ni écriture."""
    from .catalogue import CONFIG
    from .stock_reutilisable import restore_fresh
    state=Path(state or STATE)
    now=now or dt.datetime.now(dt.timezone.utc)
    book=read(state/'stock_photos_verifiees.json',{}) or {}
    registry=read(state/'programmes.json',{}) or {}
    eligible=eligible_stock(book,registry,facts)
    ready=[];invalid=[]
    for fact in eligible:
        record=book.get(fact['id'],{})
        if record.get('statut')!='PRET':continue
        if restore_fresh(fact,state,now,record):ready.append(fact['id'])
        else:invalid.append(fact['id'])
    target=CONFIG.get('stock_cible',10)
    return {'date':now.isoformat(),'nombre_en_banque':len(eligible),'prets_en_stock':len(ready),
            'stock_cible':target,'deficit':max(0,target-len(ready)), 'faits_prets':ready,
            'prets_non_verifiables':invalid,'etat_stock':'OBJECTIF_ATTEINT' if len(ready)>=target else 'STOCK_INSUFFISANT'}

def engine_version(fact):
    from .catalogues_archives import RECIPES
    return 'catalogues-v1' if fact['id'] in RECIPES else 'multi-sources-v7'

def attempt_is_deferred(fact,record,now):
    if record.get('moteur','multi-sources-v7')!=engine_version(fact):return False
    try:
        age=now-dt.datetime.fromisoformat(record['date_controle'])
        if age<dt.timedelta(0):return False
        count=record.get('echecs',0)
        if type(count) is not int or not 0<=count<=4:return False
    except (ValueError,KeyError,TypeError):return False
    if record.get('statut')=='INDISPONIBLE':return age<dt.timedelta(days=min(7,2**min(count,3)))
    if record.get('statut')=='A_REPORTER':return age<dt.timedelta(hours=4)
    return False

def preparer_stock(*,limit=5,now=None,resolver=resolve_avance):
    now=now or dt.datetime.now(dt.timezone.utc)
    from .recherche_images import reinitialiser_quota
    from .catalogue import CONFIG,independent_proofs,fingerprint
    from .stock_reutilisable import pack,restore_fresh
    if type(limit) is not int or not 0<=limit<=18:raise ValueError('Limite de préparation du stock invalide')
    reinitialiser_quota(28)
    book=read(STOCK,{}) or {}
    registry=read(STATE/'programmes.json',{}) or {}
    eligible=eligible_stock(book,registry)
    valid_ids={f['id'] for f in eligible}
    book={k:v for k,v in book.items() if k in valid_ids}
    pending=[];ready_count=0
    for f in eligible:
        rec=book.get(f['id'],{})
        try:
            age=now-dt.datetime.fromisoformat(rec['date_controle'])
        except (ValueError,KeyError,TypeError):age=dt.timedelta(days=1000)
        # A successful set lives in the shared image-cache; refresh on new week.
        if rec.get('statut')=='PRET':
            if restore_fresh(f,STATE,now,rec):
                ready_count+=1;continue
            # A bounded run may not revisit every expired set. Never count them.
            rec['statut']='A_REVALIDER'
        if attempt_is_deferred(f,rec,now):continue
        pending.append(f)
    # Priority to facts already scenarized / and those with broad public-domain corpus.
    from .catalogue import ROOT
    scenarios=(read(ROOT/'photos_scenes.json',{}) or {}).get('scenarios',{})
    from .qualite_editoriale import score
    from .catalogue import topic
    from .archives_institutionnelles import FACTS as archive_ids
    from .catalogues_archives import RECIPES
    archive_ids=archive_ids|set(RECIPES)
    # La qualité reste un filtre d'éligibilité ; essayer d'abord les corpus
    # documentaires identifiés plutôt que des photos hypothétiques.
    def priority(f):
        prior=book.get(f['id'],{})
        # Try verified institutional / curated media and partially successful
        # subjects before spending the entire budget on unknown image sources.
        return (f['id'] not in RECIPES, f['id'] not in archive_ids and f['id'] not in scenarios,
                bool(prior),str(prior.get('date_controle') or ''),-score(f),f['id'])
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
    for f in pending[:max(0,int(limit))]:
        if ready_count>=target:break
        try:
            files,proofs=resolver(f)
            if len(files)<3 or len({p.get('page') for p in proofs})<3:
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
            book[f['id']]={'statut':'PRET','date_controle':now.isoformat(),
                           'photos':len(proofs),'pages_illustrees':[p.get('page') for p in proofs],**packed}
            ready_count+=1
            attempts.append({'fait':f['id'],'statut':'PRET','photos':len(proofs)})
        except (PhotosIndisponibles,ValueError,KeyError,OSError) as exc:
            waiting='Budget de recherches atteint' in str(exc) or 'ReadTimeout' in str(exc) or 'temporairement indisponible' in str(exc)
            book[f['id']]={'statut':'A_REPORTER' if waiting else 'INDISPONIBLE',
                           'date_controle':now.isoformat(),'raison':str(exc)[:400],
                           'empreinte_fait':fingerprint(f),'moteur':engine_version(f),
                           'echecs':0 if waiting else min(4,(book.get(f['id'],{}).get('echecs',0) if book.get(f['id'],{}).get('moteur','multi-sources-v7')==engine_version(f) and type(book.get(f['id'],{}).get('echecs',0)) is int else 0)+1)}
            attempts.append({'fait':f['id'],'statut':book[f['id']]['statut'],'raison':str(exc)[:700]})
        # Persistence after each attempt, even if a subsequent API times out.
        write(STOCK,book)
    write(STOCK,book)
    protected=[]
    for f in eligible:
        restored=restore_fresh(f,STATE,now,book.get(f['id'],{}))
        if restored:protected.extend(restored[0])
    purges=limiter_cache_images(protected=protected)
    # Le nettoyage ne doit pas laisser de faux stock prêt.
    for f in eligible:
        rec=book.get(f['id'],{})
        if rec.get('statut')=='PRET' and not restore_fresh(f,STATE,now,rec):rec['statut']='A_REVALIDER'
    write(STOCK,book)
    ready_count=sum(book.get(f['id'],{}).get('statut')=='PRET' for f in eligible)
    from .catalogue import curated_proofs
    report={'date':now.isoformat(),'fichiers_cache_purges':purges,
      'nouveaux_recoupes_editorialement':sum(curated_proofs(f) for f in eligible),
      'nouveaux_decouverts_automatiquement':sum(independent_proofs(f) for f in eligible),
      'nouveaux_automatiques_prets':sum(independent_proofs(f) and book.get(f['id'],{}).get('statut')=='PRET' for f in eligible),
      'nouveaux_recoupes_photos_pretes':sum(curated_proofs(f) and book.get(f['id'],{}).get('statut')=='PRET' for f in eligible),'nombre_en_banque':len(eligible),
      'prets_en_stock':ready_count,'stock_cible':target,
      'tentatives':attempts}
    report['etat_stock']='OBJECTIF_ATTEINT' if ready_count>=target else 'STOCK_INSUFFISANT'
    report['deficit']=max(0,target-ready_count)
    write(STATE/'stock_photos_rapport.json',report)
    return report

def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('--limit',type=int,default=5)
    cli.add_argument('--audit-only',action='store_true')
    cli.add_argument('--output',type=Path)
    args=cli.parse_args()
    if args.audit_only:
        import json
        report=stock_snapshot()
        if args.output:write(args.output,report)
        print(json.dumps(report,ensure_ascii=False,indent=2))
        return
    report=preparer_stock(limit=args.limit)
    print('Photothèque :',report['prets_en_stock'],'faits prêts ; tentatives:',len(report['tentatives']))
    for t in report['tentatives']:print(t['fait'],t['statut'],t.get('raison',''))

if __name__=='__main__':main()
