"""Evidence-first Reel production. The model may improve a real cut, never block it.
No fabricated facts, manual per-subject video, fake approval or publication.
The initial cut is an unvalidated working film, not a quality certificate.
"""
import argparse,json,re,time,subprocess
from pathlib import Path
from collections import Counter
from difflib import SequenceMatcher
from shutil import copy2
from reel_recovery import atomic,sha,identity
from reel_editorial_portfolio import CYCLE,classify,REJECTED
from reel_portfolio_ledger import load
from reel_voice_language import tokens
STOP=set('le la les un une des du de d et a à en au aux est sont il elle ils elles ce cette ces se qui que qu dans sur pour par son sa ses plus comme aussi ne pas l y avec puis même'.split())
FULL=[0,0,1000,1000]
def need(ok,msg):
    if not ok:raise ValueError(msg)
def read(p):return json.loads(Path(p).read_text(encoding='utf8'))
def terms(text):return {w for w in tokens(text) if len(w)>2 and w not in STOP}
def sentence(text):
    text=' '.join(text.split())
    return text if not text or text[-1] in '.?!…' else text+'.'
def units(text):
    return [sentence(s) for s in re.split(r'(?<=[.!?])\s+',text.strip()) if s.strip()]
def unique(text):
    w=tokens(text)
    options=[x for x in w[:max(1,len(w)*2//3)] if len(x)>=4 and w.count(x)==1]
    if not options:options=[x for x in w if w.count(x)==1]
    need(options,'Aucune ancre lexicale')
    return options[min(1,len(options)-1)]
def source_script(row):
    """Compile the owner's existing fact, context and detail, not model inventions."""
    s=row['seed'];hook=sentence(s['hook']);need(len(tokens(hook))>=4,'Accroche source trop courte')
    items=[('hook',hook)]
    # Context before the factual reveal; preserve original wording and source.
    for role,field in [('context','contexte'),('reveal','fait'),('payoff','detail')]:
        for t in units(s[field]):
            if t and t not in [x[1] for x in items]:items.append((role,t))
    # A short factual clause is joined to its neighbor rather than generating filler.
    merged=[]
    for role,t in items:
        if len(tokens(t))<4 and merged and merged[-1][0]!='hook':
            merged[-1]=(role,merged[-1][1]+' '+t)
        else:merged.append((role,t))
    need(35<=sum(len(tokens(t)) for _,t in merged)<=155,'Dossier trop court ou trop long sans invention')
    need(len(merged)>=3 and len(row['records']) and len(row['archives']),'Dossier incomplet')
    result=[]
    records=[p['id'] for p in row['records']]
    for role,t in merged:
        query=terms(t)
        ranked=sorted(row['archives'],key=lambda a:(-len(query&terms(' '.join(str(a.get(k,'')) for k in ('description','role','relevance')))),a['id']))
        # Every candidate must be genuinely associated with this fact by inventory.
        # Ranking is a framing suggestion, not proof of the narrated assertion.
        ids=[a['id'] for a in ranked]
        result.append({'role':role,'text':t,'evidence_ids':records+ids,'archives':ids,'reward':t,'visual_claim':'Ressource liée au sujet; relation exacte à contrôler','spoken_anchor':unique(t)})
    return {'beats':result,'ending':result[-1]['text']}
def handoff(row):
    from reel_editorial_batch_v11 import context,hash_object,VERSION
    script=source_script(row)
    return {'version':VERSION,'fact_id':row['id'],'status':'DOCUMENTED_FIRST_CUT_ONLY','evidence_fingerprint':hash_object(context(row)),'script':script,'archives':row['archives'],'source_records':row['records'],'publication_allowed':False,'artistic_validated':False,'source_entailment_validated':False,'editorial_origin':'existing verified editorial wording; not independent re-verification'}
def genre(row):
    key=row['topic'].split('-')[0]
    if key in {'astro','blackjack','saphir','tezuka','phoenix','hokusai','naruto','manga','dragon','one'}:return 'MANGA'
    if key in {'superman','spiderman','wonderwoman','peanuts','franklin','mad','batman','urban'}:return 'COMICS'
    return 'BD'
def title_options(text):
    from reel_adaptive_director import title_fits
    words=text.split();out=[]
    for width in range(min(7,len(words)),1,-1):
        for i in range(len(words)-width+1):
            t=' '.join(words[i:i+width]).strip(' ,.!?…')
            if 2<=len(tokens(t))<=8 and len(t)<=48 and title_fits(t) and tuple(tokens(t)) not in [tuple(tokens(x)) for x in out]:out.append(t)
    need(len(out)>=3,'Accroches visuelles insuffisantes')
    return out[:3]
def region_score(region,text):
    query=terms(text)
    return max([len(query&terms(c)) for c in region.get('claims',[])]+[0])
def plan(row,h,root,images,variant=0):
    """Select operations from documentary regions, source relevance and continuity.
    No generic crop is described as a historical proof. No rotation without a
    documented reversible image. Comparisons are contextual unless verified.
    """
    import reel_adaptive_director as ad
    regions=ad.regions_for(h,root);beats=h['script']['beats'];scenes=[];prev=None;used=set()
    for i,b in enumerate(beats):
        ids=b['archives'];text=b['text'];a=ids[0];mode='hold';crop=FULL[:];target=FULL[:];other='none';secondary=FULL[:];region='none';why='Observer la ressource liée au sujet'
        choices=sorted(((region_score(r,text),k,r) for k,r in regions.items() if r['asset'] in ids),key=lambda q:(-q[0],q[1]))
        match=next(((k,r) for score,k,r in choices if score>=2 and k not in used),None)
        turn=bool(terms(text)&{'tourner','retourner','retournait','retourne','retournes','retournant','envers','degres','degrés'})
        if match:
            k,r=match;a=r['asset']
            if turn and r.get('rotatable') and i>0:
                mode='rotate';crop=r['crop'][:];target=crop[:];region=k;why='Retourner la région explicitement documentée'
            elif i and prev and prev['primary']==a and prev['crop']==FULL and r['crop']!=FULL:
                mode='focus';region=k;why='Identifier le détail documenté dans la planche'
            elif r['crop']!=FULL:
                mode='inspect';target=r['crop'][:];why='Rapprocher le détail annoté'
            used.add(k)
        if mode=='hold' and i and len(ids)>1:
            # Use two distinct images of this fact. The second image is not
            # claimed to prove the text; context is made explicit in the dossier.
            candidates=[x for x in ids if x!=a]
            other=next((x for x in candidates if x not in used),candidates[0])
            if prev and prev['primary'] in ids and prev['primary']!=a:other=a;a=prev['primary']
            mode='compare' if (i+variant)%2 else 'reveal'
            why='Mettre en relation deux ressources documentaires du sujet' if mode=='compare' else 'Introduire une autre ressource du sujet'
            used.add(other)
        if mode=='hold' and i and prev and prev['primary']==a and prev['target']!=FULL:
            mode='pull';crop=prev['target'][:];target=FULL[:];why='Restituer le contexte du document'
        # First scene begins directly on the archive; no intro.
        if i==0 and mode=='rotate':mode='hold';region='none'
        x={'mode':mode,'primary':a,'crop':crop,'target':target,'secondary':other,'secondary_crop':secondary,'region':region,'anchor':unique(text),'label':'','why':why,'visual_claim':b['visual_claim']}
        ad.validate_scene(x,b,regions);scenes.append(x);prev=x
    first=scenes[0]
    options=[{'title':t,'primary':first['primary'],'crop':first['crop'],'why':'Extrait exact de l’accroche orale'} for t in title_options(beats[0]['text'])]
    v={'engine':ad.ENGINE,'opening':{'genre':genre(row),'variants':options,'selected':variant%len(options)},'scenes':scenes,'regions':regions,'publication_allowed':False,'artistic_validated':False,'origin':'evidence-first compiler; provisional art direction'}
    ad.validate_plan(v,h,regions)
    return v
def repair_anchors(h,v,heard,duration):
    """Use only actually recognized words; change event anchor, not narration.
    No approximate timestamps or synthesized recognition. Preserve labels or drop
    a label if it cannot be synchronized; no false proof annotation.
    """
    import copy
    from reel_semantic_planner import align
    from reel_adaptive_director import validate_scene
    v=copy.deepcopy(v);beats=h['script']['beats']
    base,_=align([{**b,'visual_events':[]} for b in beats],heard,duration,1)
    for x,b,t in zip(v['scenes'],beats,base):
        words=tokens(b['text']);matched=[]
        for w in heard:
            if t['start']-.03<=float(w['start'])<t['end']-.2:
                for q in tokens(w['word']):
                    if words.count(q)==1:matched.append((q,float(w['start'])))
        need(matched,'Aucun mot reconnu pour cet événement')
        if not any(q==x['anchor'] for q,_ in matched):
            x['anchor']=next((q for q,z in matched if len(q)>=4 and z<t['end']-.4),matched[0][0]);x['label']=''
        validate_scene(x,b,v['regions'])
    return v,[{**b,'visual_events':[{'kind':'visual','word':x['anchor']}]} for b,x in zip(beats,v['scenes'])]
def choose(rows,ledger,category,attempted):
    done={x['id'] for x in ledger['entries']}|set(attempted)
    used_topics={r['topic'] for r in rows if r['id'] in done}
    result=[]
    for row in rows:
        if row['status']!='QUALIFY' or classify(row)!=category or row['id'] in done or row['id'] in REJECTED:continue
        try:s=source_script(row)
        except (ValueError,KeyError,TypeError):continue
        words=sum(len(tokens(b['text'])) for b in s['beats'])
        result.append((row['topic'] in used_topics,-min(words,100),-min(3,len(row['archives'])),row['id'],row))
    return [r[-1] for r in sorted(result,key=lambda r:r[:-1])]
def produce(root,out,category,slot,max_attempts=3):
    from reel_editorial_batch_v11 import inventory
    from reel_studio_batch_v11 import load_verified,encode
    import reel_adaptive_director as ad
    ledger=load(out/'portfolio_ledger.json')
    report=read(out/'first_cut_report.json') if (out/'first_cut_report.json').is_file() else {'attempts':[],'cuts':[],'publication_allowed':False}
    if any(c['slot']==slot for c in report['cuts']):return
    rows=inventory(root);attempted=[r['id'] for r in report['attempts']]
    for row in choose(rows,ledger,category,attempted)[:max_attempts]:
        folder=out/row['id'];folder.mkdir(parents=True,exist_ok=True)
        started=time.monotonic();entry={'id':row['id'],'category':category,'slot':slot}
        try:
            h=handoff(row);images=load_verified(h,root);v=plan(row,h,root,images)
            atomic(folder/'handoff.json',h);atomic(folder/'visual_director.json',v)
            dst=ad.render(h,v,images,root,folder,encode)
            actual=read(folder/'visual_director.json')
            atomic(folder/'render_receipt.json',{'identity':identity({'plan':actual,'handoff':h}),'sha256':sha(dst),'publication_allowed':False})
            # Keep the first real encoded cut independent of later AI review.
            frozen=folder/'first_cut';frozen.mkdir(exist_ok=True)
            for name in ('film_studio_v11.mp4','delivery.json','render_receipt.json','visual_director.json','timeline.json','captions.srt','handoff.json','voice_recovery.json'):copy2(folder/name,frozen/name)
            selected=read(folder/'voice_recovery.json')['selected']
            receipt=next(x for x in read(folder/'voice_recovery.json')['attempts'] if x['engine']==selected and x['status']=='TECHNICALLY_ADMISSIBLE')
            voice_folder=folder/(selected+'_'+('units' if receipt['segmented'] else 'continuous'))
            copy2(voice_folder/'voix.wav',frozen/'voix.wav')
            copy2(voice_folder/'voice_audit.json',frozen/'voice_audit.json')
            entry.update(status='ENCODED_UNREVIEWED',sha256=sha(dst))
            report['cuts'].append({'id':row['id'],'slot':slot,'category':category,'sha256':sha(dst),'status':'UNREVIEWED_PREVIEW'})
            report['attempts'].append(entry);atomic(out/'first_cut_report.json',report)
            print(json.dumps(entry,ensure_ascii=False),flush=True);return
        except (ValueError,RuntimeError,OSError,KeyError,TypeError,StopIteration,subprocess.SubprocessError) as exc:
            entry.update(status='REPAIR_REQUIRED',reason=str(exc)[:1200],seconds=round(time.monotonic()-started,2))
            report['attempts'].append(entry);atomic(out/'first_cut_report.json',report);print(json.dumps(entry,ensure_ascii=False),flush=True)
    atomic(out/'first_cut_report.json',report)
def refine(root,out):
    """Critique and repair actual MP4s, without deleting their first cuts."""
    from reel_studio_batch_v11 import load_verified,encode
    from reel_batch_delivery_gate import inspect
    import reel_adaptive_director as ad
    report=read(out/'first_cut_report.json') if (out/'first_cut_report.json').is_file() else {'cuts':[]}
    results=[];assignments=[]
    for cut in report['cuts']:
        fid=cut['id'];folder=out/fid
        entry={'id':fid}
        assignments.append({'id':fid,'slot':cut['slot'],'category':cut['category']})
        try:
            h=read(folder/'handoff.json');v=read(folder/'visual_director.json')
            q=ad.review(h,folder)
            if q['verdict']!='READY_FOR_HUMAN_REVIEW':
                images=load_verified(h,root)
                new=ad.planner(h,images,root,folder,previous=v,feedback=q,revision=1)
                dst=ad.render(h,new,images,root,folder,encode)
                atomic(folder/'render_receipt.json',{'identity':identity({'plan':read(folder/'visual_director.json'),'handoff':h}),'sha256':sha(dst),'publication_allowed':False})
                q=ad.review(h,folder,revision=1)
            entry.update(status=q['verdict'],defects=q['defects'])
        except (ValueError,RuntimeError,OSError,KeyError,TypeError,StopIteration,subprocess.SubprocessError) as exc:entry.update(status='REVIEW_OR_REPAIR_REQUIRED',reason=str(exc)[:1000])
        finally:
            results.append(entry);atomic(out/'review_report.json',{'results':results,'publication_allowed':False})
            atomic(out/'portfolio_plan.json',{'slots':assignments,'publication_allowed':False})
    atomic(out/'portfolio_plan.json',{'slots':assignments,'publication_allowed':False})
def main():
    from reel_editorial_batch_v11 import ROOT
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=ROOT);p.add_argument('--out',type=Path,required=True);p.add_argument('--mode',choices=('preview','refine'),required=True);p.add_argument('--index',type=int,default=0);a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    if a.mode=='refine':refine(a.root,a.out);return
    ledger=load(a.out/'portfolio_ledger.json');done={x['slot'] for x in ledger['entries']};start=0
    while all(s in done for s in range(start,start+10)):start+=10
    slots=[s for s in range(start,start+10) if s not in done]
    if a.index>=len(slots):return
    s=slots[a.index];produce(a.root,a.out,CYCLE[s%10],s)
if __name__=='__main__':main()
