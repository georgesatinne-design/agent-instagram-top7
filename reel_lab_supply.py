"""Bounded research for the Reel lab, isolated from production and Buffer."""
import argparse,hashlib,json,re,shutil
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse
from reel_recovery import atomic,sha
from reel_editorial_portfolio import classify,REJECTED
from reel_portfolio_ledger import next_plan,load

def eligible_photo(proof,fid,path):
    url=urlparse(proof.get('url_commons',''))
    return (proof.get('fact_id')==fid and proof.get('illustration_IA') is False
            and proof.get('licence','').lower().startswith(('domaine public','public domain','cc0'))
            and url.scheme=='https' and bool(url.netloc) and not url.username
            and bool(proof.get('pertinence')) and re.fullmatch('[a-f0-9]{64}',proof.get('sha256',''))
            and Path(path).is_file() and sha(path)==proof['sha256'])
def save_verified(root,fid,files,proofs):
    from PIL import Image
    if len(files)!=len(proofs):raise ValueError('Preuves et fichiers non appariés')
    base=root/'reel_lab_cache';dest=base/'assets';dest.mkdir(parents=True,exist_ok=True)
    records=[];seen=set()
    for path,proof in zip(files,proofs):
        if not eligible_photo(proof,fid,path):continue
        digest=proof['sha256']
        if digest in seen:continue
        with Image.open(path) as im:im.verify()
        with Image.open(path) as im:
            if min(im.size)<200:continue
            ext={'JPEG':'.jpg','PNG':'.png','WEBP':'.webp'}.get(im.format)
            if not ext:continue
        target=dest/(digest+ext)
        if not target.is_file() or sha(target)!=digest:shutil.copy2(path,target)
        if sha(target)!=digest:raise ValueError('Copie archive altérée')
        seen.add(digest);records.append(proof)
    if records:atomic(base/'proofs'/(fid+'.json'),{'photos':records,'publication_allowed':False})
    return len(records)
def select_research(rows,ledger,limit):
    _,p=next_plan(rows,ledger,20)
    missing=Counter(s['category'] for s in p['slots'] if s['status']=='RESEARCH_REQUIRED')
    used={e['id'] for e in ledger['entries']}
    # A missing documentary record is not repaired by finding an image.
    pending=[r for r in rows if r['status']=='RESEARCH' and r.get('records') and not r['archives']
             and r['id'] not in used and r['id'] not in REJECTED and classify(r)]
    pending.sort(key=lambda r:(-missing[classify(r)],0 if classify(r)=='popular' else 1,r['id']))
    out=[];topics=set()
    for r in pending:
        topic=r.get('topic') or r['id'].split('-')[0]
        if topic in topics:continue
        topics.add(topic);out.append(r)
        if len(out)>=limit:break
    return out,dict(missing)
def run(root,out,limit,resolver=None):
    from reel_editorial_batch_v11 import inventory,read
    from anecdotes_auto.recherche_images import resolve_avance,reinitialiser_quota
    from anecdotes_auto.photos_reelles import PhotosIndisponibles
    import requests
    root=Path(root);out=Path(out)
    if not 1<=limit<=8:raise ValueError('Budget documentaire borné')
    if resolver is None:
        from anecdotes_auto.recherche_images import discover
        def resolver(fact,cache):
            try:return resolve_avance(fact,cache=cache)
            except PhotosIndisponibles:return discover(fact,cache=cache,min_required=1,budget=5)
    ledger=load(out/'portfolio_ledger.json' if (out/'portfolio_ledger.json').is_file() else root/'reel_reference/portfolio_ledger.json')
    rows=inventory(root);candidates,missing=select_research(rows,ledger,limit)
    from reel_cinema_agent import regions
    from reel_scene_dramaturgy import contracts
    from reel_editorial_portfolio import CYCLE
    actual=Counter(classify(r) for r in rows if r['status']=='QUALIFY' and contracts(r,regions(r,root)))
    missing={k:max(0,n-actual[k]) for k,n in Counter(CYCLE).items()}
    pool=[r for r in rows if r.get('records') and classify(r) and missing[classify(r)] and r['id'] not in REJECTED and not contracts(r,regions(r,root))]
    pool.sort(key=lambda r:(-missing[classify(r)],len(r['archives']),r['id']))
    candidates=[];topics=set()
    for row in pool:
        topic=row.get('topic') or row['id']
        if topic in topics:continue
        candidates.append(row);topics.add(topic)
        if len(candidates)>=limit:break
    facts={f['id']:f for f in read(root/'anecdotes_auto/banque_initiale.json')['faits']}
    reinitialiser_quota(28)
    report={'before':dict(Counter(r['status'] for r in rows)),'deficits':missing,'attempts':[],'publication_allowed':False}
    atomic(out/'research_report.json',report)
    for row in candidates:
        fid=row['id'];result={'id':fid,'category':classify(row)}
        try:
            files,proofs=resolver(facts[fid],cache=root/'reel_lab_cache/downloads')
            count=save_verified(root,fid,files,proofs)
            result.update(status='ARCHIVES_TO_ANNOTATE' if count else 'NO_ADMISSIBLE_RIGHTS',archives=count)
        except (PhotosIndisponibles,requests.RequestException,ValueError,OSError,KeyError,RuntimeError) as exc:
            result.update(status='RESEARCH_REQUIRED',reason=str(exc)[:500])
        report['attempts'].append(result);atomic(out/'research_report.json',report)
    final_rows=inventory(root)
    report['after']=dict(Counter(r['status'] for r in final_rows))
    report['proof_ready_after']=dict(Counter(classify(r) for r in final_rows if r['status']=='QUALIFY' and contracts(r,regions(r,root))))
    atomic(out/'research_report.json',report)
    return report
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path(__file__).resolve().parent);p.add_argument('--out',type=Path,required=True);p.add_argument('--limit',type=int,default=5);a=p.parse_args()
    print(json.dumps(run(a.root,a.out,a.limit),ensure_ascii=False))
if __name__=='__main__':main()
