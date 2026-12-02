"""Persistent preview portfolio. Never records a publication or artistic approval."""
import argparse,json,re
from pathlib import Path
from collections import Counter
from reel_editorial_portfolio import CYCLE,classify,REJECTED
from reel_recovery import atomic
def read(p):return json.loads(Path(p).read_text(encoding='utf8'))
def load(p):
    data=read(p)
    if data.get('version')!=1 or data.get('publication_allowed') is not False:raise ValueError('Invalid portfolio ledger')
    entries=data['entries'];slots=set();ids=set()
    for e in entries:
        s=e['slot'];fid=e['id']
        if type(s) is not int or s<0 or s in slots or fid in ids or e['category']!=CYCLE[s%10] or not re.fullmatch('[a-f0-9]{64}',e['sha256']):raise ValueError('Invalid ledger entry')
        slots.add(s);ids.add(fid)
    return data
def next_plan(rows,ledger,limit,previous=()):
    if not 1<=limit<=20:raise ValueError('Invalid batch size')
    done={x['slot'] for x in ledger['entries']};used={x['id'] for x in ledger['entries']}|set(previous)
    start=0
    while all(s in done for s in range(start,start+10)):start+=10
    selected=[];slots=[];topics=set()
    candidates=sorted(rows,key=lambda r:(-len(r.get('archives',[])),r['id']))
    for s in range(start,start+10):
        if s in done:continue
        category=CYCLE[s%10]
        row=next((r for r in candidates if r['id'] not in used and r['id'] not in REJECTED and r.get('status')=='QUALIFY' and classify(r)==category and (r.get('topic') or r['id'].split('-')[0]) not in topics),None)
        if row and len(selected)<limit:
            selected.append(row);used.add(row['id']);topics.add(row.get('topic') or row['id'].split('-')[0])
            slots.append({'slot':s,'category':category,'id':row['id'],'status':'CANDIDATE'})
        else:slots.append({'slot':s,'category':category,'id':None,'status':'RESEARCH_REQUIRED' if not row else 'DEFERRED'})
    return selected,{'cycle_start':start,'target':dict(Counter(CYCLE)),'slots':slots,'deficits':dict(Counter(s['category'] for s in slots if s['status']=='RESEARCH_REQUIRED')),'publication_allowed':False}
def record(ledger,plan,summary,run_id):
    if summary.get('status')!='PREVIEWS_AVAILABLE' or summary.get('publication_allowed') is not False:return ledger
    entries=list(ledger['entries']);used={x['id'] for x in entries};occupied={x['slot'] for x in entries}
    planned={x['id']:x for x in plan['slots'] if x['id'] is not None}
    for film in summary['films']:
        fid=film['id'];slot=planned.get(fid)
        if not slot or fid in used or slot['slot'] in occupied:continue
        if film.get('status')!='PREVIEW_AVAILABLE' or not re.fullmatch('[a-f0-9]{64}',film.get('sha256','')):raise ValueError('Unverified preview')
        entries.append({'slot':slot['slot'],'category':slot['category'],'id':fid,'sha256':film['sha256'],'run_id':str(run_id),'status':'PREVIEW_ONLY'})
        used.add(fid);occupied.add(slot['slot'])
    return {'version':1,'entries':sorted(entries,key=lambda x:x['slot']),'publication_allowed':False}
def main():
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--run-id',required=True);a=p.parse_args()
    base=load(a.out/'portfolio_ledger.json')
    new=record(base,read(a.out/'portfolio_plan.json'),read(a.out/'delivery_summary.json'),a.run_id)
    atomic(a.out/'portfolio_ledger_next.json',new)
if __name__=='__main__':main()
