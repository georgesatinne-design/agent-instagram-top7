"""Private on-demand delivery of completed studio films, never publication.
A finished film is a file, not a successful CI status. Reuse an identical
verified master before running any generation. Artifacts remain previews
until a human approves artistic quality and publication rights.
"""
import argparse,json,hashlib,subprocess
from pathlib import Path
from shutil import copy2
from reel_recovery import atomic
def require(ok,message):
    if not ok:raise ValueError(message)
def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()
def load(path):return json.loads(Path(path).read_text(encoding='utf8'))
def verify(folder):
    folder=Path(folder)
    report=load(folder/'delivery.json')
    movie=folder/'film_studio_v7.mp4';captions=folder/'captions.srt'
    require(movie.is_file() and captions.is_file() and captions.stat().st_size>0,'Master ou sous-titres absents')
    require(sha(movie)==report['sha256'],'Master altéré')
    require(report.get('publication_allowed') is False,'Statut de publication incompatible')
    meta=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(movie)]))
    v=next(s for s in meta['streams'] if s['codec_type']=='video')
    a=next(s for s in meta['streams'] if s['codec_type']=='audio')
    duration=float(meta['format']['duration'])
    require(v['width']==1080 and v['height']==1920 and v['codec_name']=='h264' and v['r_frame_rate']=='30/1','Format vidéo non conforme')
    require(a['codec_name']=='aac' and a['channels']==2 and a['sample_rate']=='48000','Format audio non conforme')
    require(15<=duration<=90 and abs(duration-report['duration'])<.2,'Durée non conforme')
    subprocess.run(['ffmpeg','-v','error','-xerror','-i',str(movie),'-f','null','-'],check=True,timeout=120)
    return {'status':'PREVIEW_AVAILABLE','duration':duration,'sha256':report['sha256'],'artistic_validated':False,'publication_allowed':False,'voice':report.get('voice'),'captions_sha256':sha(captions)}
def deliver(folder,out):
    info=verify(folder);out=Path(out);out.mkdir(parents=True,exist_ok=True)
    for name in ('film_studio_v7.mp4','captions.srt','delivery.json','sources.json','editorial.json','timeline.json'):
        source=Path(folder)/name
        if source.is_file():copy2(source,out/name)
    require(sha(out/'film_studio_v7.mp4')==info['sha256'],'Copie altérée')
    atomic(out/'availability.json',info)
    return info
def main():
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--out',type=Path,required=True);x=p.parse_args()
    print(json.dumps(deliver(x.source,x.out),ensure_ascii=False))
if __name__=='__main__':main()
