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
                out.append({**task,'resultat':'STOCK_RECONTROLE','prets':report.get('prets_en_stock')})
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
                news()
                out.append({**task,'resultat':'PREPARATION_RELANCEE'})
            except Exception as exc:out.append({**task,'resultat':'A_REESSAYER','erreur':type(exc).__name__})
    return out
