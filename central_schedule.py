"""One calendar for the publication cycle, no Buffer call.
A scheduled receipt is only a reason not to regenerate an unchanged edition;
it is not proof of actual delivery (see publication_delivery.py).
"""
import argparse,datetime as dt,json,os
from pathlib import Path
from calendrier_editorial import PARIS,next_weekly,parse_due,slot_on
from buffer_budget import load,INITIAL_UNTIL

def has_receipt(root,kind,due):
    directory={'BD':'buffer_receipts','MANGA':'manga_buffer_receipts',
        'COMICS_HEBDO':'comics_buffer_receipts','COMICS_MENSUEL':'comics_buffer_receipts'}[kind]
    from historique_editions import edition_key
    for p in (root/directory).glob('*.json'):
        try:
            r=json.loads(p.read_text(encoding='utf8'))
            if r.get('statut')=='POST_PROGRAMME' and r.get('id_buffer') and edition_key(r.get('edition',p.stem))[0]==kind and parse_due(r['date_programmee_utc'])==parse_due(due):
                return True
        except (ValueError,KeyError,TypeError,OSError):continue
    return False

def daily_receipt(root,folder,day):
    path=root/folder/(day.isoformat()+'.json')
    try:
        r=json.loads(path.read_text(encoding='utf8'))
        return r.get('etat')=='PROGRAMME' and bool(r.get('id_buffer'))
    except (OSError,ValueError,TypeError):return False

def decisions(root,now,phase,api_ready):
    if phase not in ('full','retry','story'):raise ValueError('Phase inconnue')
    root=Path(root);now=now.astimezone(PARIS);day=now.date();wd=day.weekday()
    full=phase=='full';production=phase!='story'
    def missing(kind):
        return not has_receipt(root,kind,next_weekly(kind,now))
    # During a known outage, only offline production is permitted.
    return {'bd':production and wd in (2,3,4,5) and missing('BD'),
        'manga':production and wd in (4,5,6,0,1,2) and missing('MANGA'),
        'comics':production and ((wd in (6,0,1,2,3) and missing('COMICS_HEBDO')) or day.day<=14),
        'actus':production and wd in (6,0) and not daily_receipt(root,'actus_state',parse_due(next_weekly('ACTUS',now)).date()),
        'anecdotes':api_ready and full,
        'story':api_ready and phase in ('full','story') and not daily_receipt(root,'stories_state',day) and now<dt.datetime.combine(day,dt.time(19,45),tzinfo=PARIS),
        'audit':api_ready and full,
        'marketing':api_ready and full and wd==0,
        'api_ready':api_ready,
        'reels':False}

def main():
    p=argparse.ArgumentParser();p.add_argument('--phase',choices=('full','retry','story'),required=True);p.add_argument('--root',default='.');args=p.parse_args()
    now=dt.datetime.now(dt.timezone.utc)
    ready=False
    try:
        state=load(Path(os.environ.get('ILLYADERA_BUFFER_BUDGET','/tmp/illyadera-buffer-budget/state.json')))
        ready=now.timestamp()>=max(INITIAL_UNTIL,state['blocked_until'])
    except (OSError,ValueError,RuntimeError,TypeError):pass
    data=decisions(Path(args.root),now,args.phase,ready)
    print(json.dumps(data,ensure_ascii=False))
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf8') as out:
            for k,v in data.items():out.write(k+'='+str(v).lower()+'\n')
if __name__=='__main__':main()
