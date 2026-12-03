"""Delivery is a verified preview, not a green workflow. No production access."""
import argparse,hashlib,json,subprocess
from pathlib import Path

def read(p):
    return json.loads(p.read_text(encoding='utf8'))

def inspect(out,strict=False,only=None):
    films=[];invalid=[]
    for movie in sorted(out.glob('*/film_studio_v11.mp4')):
        if only is not None and movie.parent.name!=only:continue
        try:
            d=read(movie.parent/'delivery.json')
            r=read(movie.parent/'render_receipt.json')
            digest=hashlib.sha256(movie.read_bytes()).hexdigest()
            if movie.stat().st_size==0 or digest!=d.get('sha256') or digest!=r.get('sha256'):
                raise ValueError('Master non vérifié')
            if d.get('publication_allowed') is not False or r.get('publication_allowed') is not False:
                raise ValueError('Statut de publication incompatible')
            if strict and d.get('engine')!='adaptive-documentary-v18':raise ValueError('Ancien moteur non admissible')
            if d.get('engine')=='adaptive-documentary-v18':
                q=read(movie.parent/'review_receipt.json')
                if q.get('sha256')!=digest or q.get('verdict')!='READY_FOR_HUMAN_REVIEW' or q.get('defects') or q.get('publication_allowed') is not False:raise ValueError('Film refusé ou critique absente')
            if strict:
                if d.get('voice',{}).get('duration_target_met') is False:raise ValueError('Durée hors cible : aperçu court conservé, pas de validation finale')
                if not (movie.parent/'captions.srt').is_file() or not (movie.parent/'captions.srt').stat().st_size:raise ValueError('Sous-titres absents')
                meta=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(movie)],timeout=30))
                v=next(s for s in meta['streams'] if s['codec_type']=='video');a=next(s for s in meta['streams'] if s['codec_type']=='audio')
                duration=float(meta['format']['duration'])
                if v['codec_name']!='h264' or v['width']!=1080 or v['height']!=1920 or v['r_frame_rate']!='30/1' or a['codec_name']!='aac' or a['sample_rate']!='48000' or a['channels']!=2 or abs(duration-float(d['duration']))>.3:raise ValueError('Master non conforme')
                subprocess.run(['ffmpeg','-v','error','-xerror','-i',str(movie),'-f','null','-'],check=True,timeout=120)
            films.append({'id':movie.parent.name,'sha256':digest,'duration':d.get('duration'),'status':'PREVIEW_AVAILABLE'})
        except (OSError,ValueError,TypeError,AttributeError,KeyError,StopIteration,subprocess.SubprocessError) as e:
            invalid.append({'id':movie.parent.name,'reason':str(e)})
    reports={}
    for name in ('batch','direct','render','review'):
        p=out/(name+'_report.json')
        if p.is_file():
            try:reports[name]=read(p).get('results',[])
            except (OSError,ValueError,AttributeError):reports[name]=[]
    return {'status':'PREVIEWS_AVAILABLE' if films else 'NO_VERIFIED_DELIVERY','films':films,'invalid':invalid,'stage_results':reports,'publication_allowed':False,'artistic_validated':False}

def main():
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--strict',action='store_true');a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    result=inspect(a.out,a.strict)
    (a.out/'delivery_summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(result,ensure_ascii=False))
    if result['status']!='PREVIEWS_AVAILABLE':raise SystemExit(1)
if __name__=='__main__':main()
