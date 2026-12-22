"""Contrôle du dernier journal privé, sans accès réseau."""
import datetime as dt
import json
from zoneinfo import ZoneInfo

PARIS=ZoneInfo('Europe/Paris')


def absences(journal,now):
    day=now.astimezone(PARIS).date()
    records=journal.get(day.isoformat(),{})
    missing=[]
    for hour in (5,14):
        scheduled=dt.datetime.combine(day,dt.time(hour,17),PARIS)
        if now.astimezone(PARIS)<scheduled+dt.timedelta(minutes=75):continue
        if not any(r.get('etat')=='TERMINE' and scheduled<=dt.datetime.fromisoformat(k).astimezone(PARIS)<scheduled+dt.timedelta(minutes=75)
                   for k,r in records.items()):
            missing.append(hour)
    return missing


if __name__=='__main__':
    import sys
    with open(sys.argv[1]) as stream:journal=json.load(stream)
    if absences(journal,dt.datetime.now(dt.timezone.utc)):
        raise SystemExit('::error::Cycle absent, interrompu ou sauvegarde en retard')
