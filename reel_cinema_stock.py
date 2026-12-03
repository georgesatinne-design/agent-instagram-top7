"""Stock of real, retained, validated Cinema masters. Laboratory only.
A proposed film cannot approve itself. No publishing or paid service.
"""
import argparse,json,os,re,subprocess
from pathlib import Path
from collections import Counter
from reel_recovery import atomic,sha
TARGET={'popular':10,'discoveries':6,'heritage':4}
STATUSES={'AWAITING_REVIEW','APPROVED_READY','USED','REJECTED','EXPIRED'}
def need(ok,msg):
    if not ok:raise ValueError(msg)
def read(p):return json.loads(Path(p).read_text(encoding='utf8'))
def load_stock(p):
    s=read(p)
    need(s.get('version')==1 and s.get('target')==TARGET and s.get('publication_allowed') is False,'Invalid stock manifest')
    seen=set()
    for e in s['entries']:
        need(e['id'] not in seen and e['category'] in TARGET and e['status'] in STATUSES,'Invalid entry')
        need(re.fullmatch(r'[a-f0-9]{64}',e['sha256']) and type(e['artifact_id']) is int and e['artifact_id']>0,'Missing immutable movie identity')
        need(e['path'].endswith('.mp4') and not Path(e['path']).is_absolute() and '..' not in Path(e['path']).parts,'Invalid artifact path')
        if e['status']=='APPROVED_READY':
            a=e.get('approval',{})
            need(a.get('sha256')==e['sha256'] and a.get('owner_confirmed') is True and a.get('facts_confirmed') is True and a.get('rights_confirmed') is True and a.get('technical_confirmed') is True,'Invalid approval')
        seen.add(e['id'])
    return s
def live_artifact(artifact_id,repo):
    try:
        raw=subprocess.check_output(['gh','api',f'repos/{repo}/actions/artifacts/{artifact_id}'],timeout=20,stderr=subprocess.DEVNULL)
        a=json.loads(raw)
        return a.get('expired') is False and a.get('size_in_bytes',0)>0
    except (OSError,ValueError,subprocess.SubprocessError):return False
def stock_status(s,live):
    ready=Counter();pending=Counter();unavailable=[]
    for e in s['entries']:
        if e['status'] not in ('APPROVED_READY','AWAITING_REVIEW'):continue
        if not live(e['artifact_id']):unavailable.append(e['id']);continue
        (ready if e['status']=='APPROVED_READY' else pending)[e['category']]+=1
    deficits={k:max(0,TARGET[k]-ready[k]) for k in TARGET}
    return {'ready':{k:ready[k] for k in TARGET},'pending':{k:pending[k] for k in TARGET},'deficits':deficits,'ready_total':sum(ready.values()),'pending_total':sum(pending.values()),'unavailable':unavailable}
def next_category(s,live):
    q=stock_status(s,live)
    # First prove the new production quality before filling a warehouse of bad cuts.
    # Three review candidates maximum until the owner has approved a Cinema cut.
    bootstrap=not any(e['status'] in ('APPROVED_READY','USED') and e.get('approval',{}).get('owner_confirmed') is True for e in s['entries'])
    max_pending=3 if bootstrap else 20
    if q['pending_total']>=max_pending:return None,q,'WAITING_FOR_REVIEW'
    gaps={k:q['deficits'][k]-q['pending'][k] for k in TARGET}
    choices=[k for k in TARGET if gaps[k]>0]
    if not choices:return None,q,'STOCK_OR_REVIEW_QUEUE_FULL'
    # Prevent endless identical failures; a new engine revision resets the failure circuit.
    recent=s.get('attempts',[])[-2:]
    if len(recent)==2 and all(x.get('status')=='NO_MOVIE' for x in recent) and recent[0].get('engine_revision')==recent[1].get('engine_revision'):
        return None,q,'REPAIR_REQUIRED'
    category=max(choices,key=lambda k:(gaps[k]/TARGET[k],gaps[k]))
    return category,q,'REFILL_REQUIRED'
def produce(root,out,stock,repo,revision,run_id):
    from reel_cinema_agent import choose,choose_by_editor,subject,ERRORS
    from reel_editorial_batch_v11 import inventory
    from reel_creative_v2 import ask
    from shutil import copy2
    from reel_recovery import atomic
    out.mkdir(parents=True,exist_ok=True)
    package=out/'stock-package';package.mkdir(exist_ok=True)
    category,status,reason=next_category(stock,lambda aid:live_artifact(aid,repo))
    report={'category':category,'stock':status,'status':reason,'run_id':str(run_id),'engine_revision':revision,'publication_allowed':False,'attempts':[]}
    def save():atomic(package/'stock_result.json',report)
    save()
    if not category:return
    excluded={e['id'] for e in stock['entries'] if e['status']!='EXPIRED'}
    for attempt in stock.get('attempts',[]):
        if attempt.get('engine_revision')==revision and attempt.get('status')=='NO_MOVIE':excluded.update(x['id'] for x in attempt.get('attempts',[]))
    candidates=choose_by_editor(choose(inventory(root),category,excluded),out/'stock_selection',ask)
    for row in candidates[:3]:
        folder=out/row['id'];entry={'id':row['id']}
        try:entry.update(subject(row,root,folder))
        except ERRORS as e:
            if (folder/'latest_cut.json').is_file():entry.update(read(folder/'latest_cut.json'))
            else:entry.update(status='REPAIR_REQUIRED',reason=str(e)[:800])
        report['attempts'].append(entry);save()
        if 'path' not in entry:continue
        movie=folder/entry['path']
        need(movie.is_file() and sha(movie)==entry['sha256'],'Movie missing or altered')
        target=package/row['id'];target.mkdir(exist_ok=True)
        copy2(movie,target/'film_cinema.mp4')
        for name in ('delivery.json','review_receipt.json','story.json','timeline.json','captions.srt','sound_design.json','encoded_review.jpg'):
            p=movie.parent/name
            if p.is_file():copy2(p,target/name)
        report.update(status='AWAITING_REVIEW',id=row['id'],sha256=entry['sha256'],path=row['id']+'/film_cinema.mp4',review_status=entry['status']);save();return
    report['status']='NO_MOVIE';save()
def record(s,result,artifact_id):
    if any(x['run_id']==result['run_id'] for x in s['attempts']):return s
    if result['status']=='AWAITING_REVIEW':
        need(artifact_id>0,'No artifact')
        if not any(x['id']==result['id'] for x in s['entries']):
            s['entries'].append({k:result[k] for k in ('id','category','sha256','path','run_id','review_status')}|{'status':'AWAITING_REVIEW','artifact_id':artifact_id})
    if result['status'] in ('AWAITING_REVIEW','NO_MOVIE'):s['attempts'].append(result)
    return s
def main():
    p=argparse.ArgumentParser();p.add_argument('mode',choices=('status','produce','record'));p.add_argument('--root',type=Path,default=Path(__file__).resolve().parent);p.add_argument('--out',type=Path,required=True);p.add_argument('--manifest',type=Path,required=True);p.add_argument('--repo',default=os.getenv('GITHUB_REPOSITORY',''));p.add_argument('--revision',default='');p.add_argument('--run-id',default=os.getenv('GITHUB_RUN_ID',''));p.add_argument('--artifact-id',type=int,default=0);a=p.parse_args()
    s=load_stock(a.manifest)
    if a.mode=='status':
        category,q,reason=next_category(s,lambda aid:live_artifact(aid,a.repo));print(json.dumps({'category':category,'reason':reason,**q},ensure_ascii=False));return
    if a.mode=='produce':produce(a.root,a.out,s,a.repo,a.revision,a.run_id);return
    result=read(a.out/'stock-package/stock_result.json');atomic(a.manifest,record(s,result,a.artifact_id))
if __name__=='__main__':main()
