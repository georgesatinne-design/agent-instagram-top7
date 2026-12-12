"""Reprises documentaires bornées, sans appel d'écriture Buffer."""
import datetime as dt
from pathlib import Path
from qualite_illyadera import quality_snapshot,repair_advice
def execute(root,*,now=None,stock=None,news=None):
    root=Path(root);now=now or dt.datetime.now(dt.timezone.utc)
    tasks=repair_advice(quality_snapshot(root));out=[]
    for task in tasks:
        kind=task['agent']
        if kind=='ANECDOTES':
            try:
                if stock is None:
                    from anecdotes_auto.stock_images import preparer_stock
                    stock=preparer_stock
                report=stock(limit=2,now=now)
                ready=report.get('prets_en_stock')
                if type(ready) is not int or ready<0:raise ValueError('Preuve du stock absente')
                out.append({**task,'resultat':'STOCK_RECONTROLE' if ready else 'STOCK_VIDE','prets':ready})
            except Exception as exc:out.append({**task,'resultat':'A_REESSAYER','erreur':type(exc).__name__})
        elif kind=='ACTUS':
            # Rechercher et valider à nouveau les médias, sans modifier la file.
            from calendrier_editorial import next_weekly,parse_due
            due=next_weekly('ACTUS',now)
            if parse_due(due).date().isoformat()!=task['reference']:
                out.append({**task,'resultat':'HORS_EDITION_ACTIVE'});continue
            try:
                if news is None:
                    from actus_9e_art.run import prepare
                    import os
                    news=lambda:prepare(os.environ['GITHUB_REPOSITORY'],now=now)
                import json
                from media_integrite import verify_pages
                from qualite_publication import check_news_plan
                path=root/'sorties'/'actus_9e_art'/'plan.json'
                before=path.stat().st_mtime_ns if path.exists() else None
                news()
                if path.stat().st_mtime_ns==before:raise ValueError('Plan non renouvelé')
                plan=json.loads(path.read_text(encoding='utf8'))
                if plan.get('skip') or plan.get('etat')=='EN_COURS':
                    out.append({**task,'resultat':'CONTROLE_RECU_REQUIS'})
                    continue
                if plan.get('date')!=task['reference'] or plan.get('etat')!='PRET':
                    raise ValueError('Édition incorrecte')
                check_news_plan(plan)
                folder=(root/plan['folder']).resolve()
                if not folder.is_relative_to((root/'public_media'/'actus_9e_art').resolve()):
                    raise ValueError('Dossier hors actualités')
                verify_pages(folder,plan['names'],count=6)
                out.append({**task,'resultat':'PREPARATION_VERIFIEE'})
            except Exception as exc:out.append({**task,'resultat':'A_REESSAYER','erreur':type(exc).__name__})
    return out
