"""Contrôle du dernier journal privé, sans accès réseau."""
import datetime as dt
import json
from zoneinfo import ZoneInfo

PARIS=ZoneInfo('Europe/Paris')
HEURES=(1,9)


def absences(journal,now):
    day=now.astimezone(PARIS).date()
    records=journal.get(day.isoformat(),{})
    missing=[]
    for hour in HEURES:
        scheduled=dt.datetime.combine(day,dt.time(hour,17),PARIS)
        if now.astimezone(PARIS)<scheduled+dt.timedelta(minutes=75):continue
        end=scheduled.replace(hour=HEURES[-1]) if hour==HEURES[0] else scheduled.replace(hour=HEURES[0])+dt.timedelta(days=1)
        if not any(r.get('etat')=='TERMINE' and scheduled<=dt.datetime.fromisoformat(k).astimezone(PARIS)<end
                   and dt.datetime.fromisoformat(k)<=now
                   for k,r in records.items()):
            missing.append(hour)
    return missing

def production(journal,now):
    """Un cycle terminé n'est pas nécessairement un dossier prêt."""
    day=now.astimezone(PARIS).date()
    def last(date):
        records=journal.get(date.isoformat(),{})
        complete=[]
        for key,row in records.items():
            try:
                if isinstance(row,dict) and row.get('etat')=='TERMINE' and dt.datetime.fromisoformat(key)<=now:
                    complete.append((key,row))
            except (ValueError,TypeError):continue
        return max(complete,key=lambda pair:pair[0])[1] if complete else {}
    row=last(day)
    codes={code for code in row.get('alertes',[]) if isinstance(code,str)}
    # Retard réel : faire échouer la veille même si les traitements ont retourné 0.
    failures={code for code in codes if code.startswith('RETARD_')}
    history=[last(day-dt.timedelta(days=i)) for i in range(3)]
    def low(record):
        stock=record.get('reserve',{})
        return isinstance(stock,dict) and type(stock.get('prets')) is int and stock['prets']<10
    if all(low(record) for record in history):failures.add('RESERVE_INSUFFISANTE_3_JOURS')
    return sorted(codes-failures),sorted(failures),row.get('reserve',{})


if __name__=='__main__':
    import sys
    with open(sys.argv[1]) as stream:journal=json.load(stream)
    now=dt.datetime.now(dt.timezone.utc)
    warnings,failures,stock=production(journal,now)
    print('RESERVE_REELLE',json.dumps(stock,ensure_ascii=False))
    for code in warnings:print('::warning::'+code)
    for code in failures:print('::error::'+code)
    if absences(journal,now) or failures:
        raise SystemExit('::error::Cycle absent, interrompu, production en retard ou réserve durablement insuffisante')
