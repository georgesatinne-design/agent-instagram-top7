"""Autonomous recovery supervisor, laboratory only.
A subject is a transaction: write -> direct -> voice/render -> critique -> verify.
Recover the failing stage before trying another candidate of the same portfolio.
No false success, fabricated facts, manual fallback, paid service or publication.
"""
import argparse,json,signal,time,subprocess
from pathlib import Path
from shutil import copy2
from contextlib import contextmanager
from reel_recovery import Recovery,atomic,sha,identity
from reel_portfolio_ledger import load,next_plan,record
from reel_batch_delivery_gate import inspect
ERRORS=(ValueError,RuntimeError,OSError,KeyError,TypeError,StopIteration,subprocess.SubprocessError)
class BudgetExpired(BaseException):pass
@contextmanager
def timebox(seconds):
    if seconds<=0:raise BudgetExpired('Budget de calcul épuisé')
    old=signal.signal(signal.SIGALRM,lambda *_: (_ for _ in ()).throw(BudgetExpired('Budget de calcul du sujet épuisé')))
    signal.setitimer(signal.ITIMER_REAL,seconds)
    try:yield
    finally:
        signal.setitimer(signal.ITIMER_REAL,0);signal.signal(signal.SIGALRM,old)
def read(p):return json.loads(Path(p).read_text(encoding='utf8'))
def need(ok,msg):
    if not ok:raise ValueError(msg)
def preserve_cut(folder,revision):
    target=folder/('cuts/revision_'+str(revision));target.mkdir(parents=True,exist_ok=True)
    for name in ('film_studio_v11.mp4','delivery.json','visual_director.json','render_receipt.json','review_receipt.json','timeline.json','captions.srt'):
        p=folder/name
        if p.is_file():copy2(p,target/name)
    # A subsequent failed repair cannot accidentally approve the old cut.
    (folder/'review_receipt.json').unlink(missing_ok=True)
def all_feedback(h,error):
    return {'technical_error':str(error)[:700],'defects':[{'beat':i,'problem':'Plan ou chronologie non admissible','repair':'Corriger précisément le diagnostic, conserver les preuves et la narration.'} for i in range(len(h['script']['beats']))]}
def subject(root,out,row,judge=None):
    from reel_editorial_batch_v11 import process,context,hash_object,VERSION
    from reel_studio_batch_v11 import load_verified,encode
    from reel_creative_v2 import ask
    import reel_adaptive_director as ad
    judge=judge or ask
    folder=out/row['id'];folder.mkdir(parents=True,exist_ok=True)
    journal=Recovery(folder)
    key={'evidence':context(row),'version':VERSION,'code':{n:sha(root/n) for n in ('reel_autonomous_cycle.py','reel_compact_editorial.py','reel_director_staged.py','reel_editorial_batch_v11.py','reel_adaptive_director.py','reel_studio_batch_v11.py','reel_voice_native.py')}}
    def write():process(row,folder,judge)
    def verify_script():
        h=read(folder/'handoff.json')
        need(h['status']=='DRAFT_REQUIRES_SOURCE_AND_ART_REVIEW' and h['evidence_fingerprint']==hash_object(context(row)) and h['publication_allowed'] is False,'Scénario non admissible')
    journal.run('supervisor_script',key,['handoff.json'],[('rédaction avec décomposition et changement d’angle',write)],validate=verify_script)
    h=read(folder/'handoff.json');images=load_verified(h,root);regions=ad.regions_for(h,root)
    plan_key={**key,'handoff_sha':sha(folder/'handoff.json')}
    def validate_plan():ad.validate_plan(read(folder/'visual_director.json'),h,regions)
    def director_repair():
        errors=journal.data['events'][-1].get('error','Plan non admissible')
        ad.planner(h,images,root,folder,judge=judge,feedback=all_feedback(h,errors),revision=1)
    journal.run('supervisor_direction',plan_key,['visual_director.json'],[('réalisation adaptée',lambda:ad.planner(h,images,root,folder,judge=judge)),('nouvelle partition selon le diagnostic',director_repair)],validate=validate_plan)
    v=read(folder/'visual_director.json')
    # One independently verified checkpoint per encoded cut; retain rejected MP4s.
    for revision in range(3):
        try:
            def render():
                dst=ad.render(h,v,images,root,folder,encode)
                atomic(folder/'render_receipt.json',{'identity':identity({'plan':v,'handoff':h,'code':key['code']}),'sha256':sha(dst),'publication_allowed':False})
            def verify_render():
                movie=folder/'film_studio_v11.mp4';d=read(folder/'delivery.json');r=read(folder/'render_receipt.json')
                need(sha(movie)==d['sha256']==r['sha256'] and d['engine']==ad.ENGINE and d['publication_allowed'] is False,'Reçu de rendu invalide')
            journal.run('supervisor_render_'+str(revision),{**plan_key,'plan':v},['film_studio_v11.mp4','delivery.json','render_receipt.json','captions.srt','timeline.json'],[('voix Estelle, alignement, montage',render)],validate=verify_render)
            critique=ad.review(h,folder,judge=judge,revision=revision)
            if critique['verdict']=='READY_FOR_HUMAN_REVIEW':
                result=inspect(out,strict=True,only=row['id'])
                need(len(result['films'])==1,'Contrôle du master refusé : '+str(result['invalid']))
                journal.event('supervisor','PREVIEW_AVAILABLE',revision=revision)
                return result['films'][0]
            journal.event('supervisor','CRITIQUE_REFUS',revision=revision,verdict=critique['verdict'],defects=critique['defects'])
            feedback=critique
        except ERRORS as exc:
            journal.event('supervisor','REPAIR_REQUIRED',revision=revision,error=str(exc)[:800])
            feedback=all_feedback(h,exc)
        preserve_cut(folder,revision)
        if revision==2:break
        try:
            v=ad.planner(h,images,root,folder,judge=judge,previous=v,feedback=feedback,revision=revision+2)
        except ERRORS as exc:
            journal.event('supervisor','REPLAN_FAILED',revision=revision,error=str(exc)[:800])
            if revision==1:raise
            v=ad.planner(h,images,root,folder,judge=judge,feedback=all_feedback(h,exc),revision=revision+10)
    raise ValueError('Film non livrable après trois montages, coupes conservées')
def cycle(root,out,rows,ledger,target,work=subject,minutes=120,max_candidates=6):
    out.mkdir(parents=True,exist_ok=True)
    deadline=time.monotonic()+minutes*60
    initial=ledger;current=ledger;attempted=[];assignments=[];films=[];results=[]
    def checkpoint():
        atomic(out/'portfolio_plan.json',{'slots':assignments,'publication_allowed':False})
        atomic(out/'autonomous_report.json',{'target':target,'films':films,'results':results,'remaining_budget_s':max(0,round(deadline-time.monotonic())),'publication_allowed':False})
        atomic(out/'batch_report.json',{'results':results,'publication_allowed':False})
    checkpoint()
    while len(films)<target and len(attempted)<max_candidates and deadline-time.monotonic()>120:
        selected,p=next_plan(rows,current,1,attempted)
        if not selected:break
        row=selected[0];fid=row['id'];attempted.append(fid)
        slot=next(s for s in p['slots'] if s['id']==fid)
        assignments.append(slot);started=time.monotonic();checkpoint()
        result={'id':fid,'slot':slot['slot'],'category':slot['category']}
        try:
            # Reserve enough time for an independent subject and final artifact upload.
            seconds=min(45*60,max(1,deadline-time.monotonic()-60))
            with timebox(seconds):film=work(root,out,row)
            need(film['id']==fid and film['status']=='PREVIEW_AVAILABLE','Reçu sujet invalide')
            new=record(current,{'slots':[slot]},{'status':'PREVIEWS_AVAILABLE','films':[film],'publication_allowed':False},'local-cycle')
            need(len(new['entries'])==len(current['entries'])+1,'Reçu non inscriptible')
            current=new;films.append(film);result['status']='PREVIEW_AVAILABLE'
        except ((BudgetExpired,)+ERRORS) as exc:
            result.update(status='REPAIR_OR_NEXT_CANDIDATE',reason=str(exc)[:1000])
        finally:
            result['elapsed_seconds']=round(time.monotonic()-started,2);results.append(result);checkpoint()
    return {'films':films,'results':results,'initial_count':len(initial['entries']),'publication_allowed':False}
def main():
    from reel_editorial_batch_v11 import inventory,ROOT
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=ROOT);p.add_argument('--out',type=Path,required=True);p.add_argument('--target',type=int,default=3);p.add_argument('--minutes',type=int,default=120);p.add_argument('--max-candidates',type=int,default=6);a=p.parse_args()
    need(1<=a.target<=3 and 3<=a.minutes<=125 and a.target<=a.max_candidates<=9,'Budget non autorisé')
    ledger=load(a.out/'portfolio_ledger.json')
    result=cycle(a.root,a.out,inventory(a.root),ledger,a.target,minutes=a.minutes,max_candidates=a.max_candidates)
    print(json.dumps(result,ensure_ascii=False))
if __name__=='__main__':main()
