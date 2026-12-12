"""Contrôles structurels bornés des automatisations attendues, sans lecture des secrets."""
import datetime as dt
import re
from pathlib import Path
from .controle import load
from calendrier_editorial import aware,slot_on


def inspect(root):
    from pilotage_illyadera import EXPECTED
    root=Path(root)
    folder=root/'.github'/'workflows'
    reports={}
    for file in sorted(set(EXPECTED)|{p.name for p in folder.glob('*.yml')}):
        path=folder/file
        doc=path.read_text(encoding='utf8') if path.is_file() else ''
        cron=re.findall(r'^\s*-\s*cron:\s*([^#\n]+)',doc,re.M)
        scheduled=bool(cron and re.search(r'^  schedule:\s*$',doc,re.M))
        reports[file]={
            'declenchement':('PLANIFIE' if scheduled else 'DECLENCHEUR_MANQUANT' if file in EXPECTED
                             else 'EVENEMENT' if re.search(r'^  (push|pull_request):',doc,re.M)
                             else 'MANUEL'),
            'secrets_requis':sorted(set(re.findall(r'secrets\.([A-Za-z0-9_]+)',doc))),
        }
    return reports


def reel_needed(root,now):
    """Ne pas télécharger les modèles quand l'anecdote du mercredi manque."""
    root=Path(root)
    local=aware(now)
    for i in range(8):
        day=local.date()+dt.timedelta(days=i)
        if day.weekday()==2 and slot_on(day)>local+dt.timedelta(minutes=90):
            path=root/'anecdotes_state'/'programmes.json'
            registry=load(path)
            if not registry:raise ValueError('Registre des anecdotes vide ou illisible')
            record=registry.get(day.isoformat(),{})
            if not isinstance(record,dict):raise ValueError('Anecdote illisible')
            return record.get('etat')=='PROGRAMME'
    raise RuntimeError('Créneau du mercredi non identifié')


if __name__=='__main__':
    import os
    needed=reel_needed(Path('.'),dt.datetime.now(dt.timezone.utc))
    with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf8') as out:
        print('needed='+str(needed).lower(),file=out)
    if not needed:print('::notice::Réel en attente du carrousel validé. Nouvelle vérification au prochain passage.')
