"""Delivery is a verified preview, not a green workflow. No production access."""
import argparse,hashlib,json
from pathlib import Path

def read(p):
    return json.loads(p.read_text(encoding='utf8'))

def inspect(out):
    films=[];invalid=[]
    for movie in sorted(out.glob('*/film_studio_v11.mp4')):
        try:
            d=read(movie.parent/'delivery.json')
            r=read(movie.parent/'render_receipt.json')
            digest=hashlib.sha256(movie.read_bytes()).hexdigest()
            if movie.stat().st_size==0 or digest!=d.get('sha256') or digest!=r.get('sha256'):
                raise ValueError('Master non vérifié')
            if d.get('publication_allowed') is not False or r.get('publication_allowed') is not False:
                raise ValueError('Statut de publication incompatible')
            if d.get('engine')=='adaptive-documentary-v18':
                q=read(movie.parent/'review_receipt.json')
                if q.get('sha256')!=digest or q.get('verdict')!='READY_FOR_HUMAN_REVIEW' or q.get('defects') or q.get('publication_allowed') is not False:raise ValueError('Film refusé ou critique absente')
            films.append({'id':movie.parent.name,'sha256':digest,'duration':d.get('duration'),'status':'PREVIEW_AVAILABLE'})
        except (OSError,ValueError,TypeError,AttributeError) as e:
            invalid.append({'id':movie.parent.name,'reason':str(e)})
    reports={}
    for name in ('batch','direct','render','review'):
        p=out/(name+'_report.json')
        if p.is_file():
            try:reports[name]=read(p).get('results',[])
            except (OSError,ValueError,AttributeError):reports[name]=[]
    return {'status':'PREVIEWS_AVAILABLE' if films else 'NO_VERIFIED_DELIVERY','films':films,'invalid':invalid,'stage_results':reports,'publication_allowed':False,'artistic_validated':False}

def main():
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    result=inspect(a.out)
    (a.out/'delivery_summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(result,ensure_ascii=False))
    if result['status']!='PREVIEWS_AVAILABLE':raise SystemExit(1)
if __name__=='__main__':main()
