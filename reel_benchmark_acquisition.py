"""Read-only, bounded acquisition of openly licensed reference videos.
Technical signals are not human narrative analysis or social performance.
No private content, no tokens, no bypass; files remain ephemeral.
"""
import argparse,hashlib,json,math,subprocess,tempfile
from pathlib import Path
from urllib.parse import urlparse
import requests,numpy as np
from PIL import Image,ImageDraw,ImageOps

API='https://commons.wikimedia.org/w/api.php'
UA='IllyaderaResearch/1.0 (https://github.com/georgesatinne-design/agent-instagram-top7; open media analysis)'
MAX_BYTES=65*1024*1024
MAX_SECONDS=180
def rights(meta):
    def v(k):return str(meta.get(k,{}).get('value','')).strip()
    license=v('LicenseShortName').lower()
    url=v('LicenseUrl')
    if license.startswith('cc0') and 'creativecommons.org/publicdomain/zero/' in url:return True
    if license.startswith(('cc by ','cc by-sa ')) and v('Artist') and url.startswith(('https://creativecommons.org/licenses/','http://creativecommons.org/licenses/')):return True
    # Public domain metadata can be jurisdiction-specific: only candidates for manual review.
    return False
def metadata(session,title):
    r=session.get(API,params={'action':'query','format':'json','formatversion':2,'titles':title,'prop':'imageinfo','iiprop':'url|size|mime|extmetadata|sha1'},timeout=(8,30));r.raise_for_status()
    pages=r.json()['query']['pages']
    if len(pages)!=1 or not pages[0].get('imageinfo'):raise ValueError('Notice introuvable')
    info=pages[0]['imageinfo'][0]
    if not rights(info.get('extmetadata',{})):raise ValueError('Licence non acceptée automatiquement')
    if not info.get('mime','').startswith('video/') or not 0<info.get('size',0)<=MAX_BYTES:raise ValueError('Format ou taille hors limite')
    return info
def download(session,info,path):
    url=info['url']
    def allowed(u):
        p=urlparse(u);return p.scheme=='https' and p.hostname=='upload.wikimedia.org' and not p.username and not p.password
    if not allowed(url):raise ValueError('Hôte non autorisé')
    h=hashlib.sha256();size=0
    with session.get(url,stream=True,allow_redirects=False,timeout=(8,40)) as r:
        if r.status_code!=200:raise ValueError('Téléchargement HTTP '+str(r.status_code))
        with path.open('wb') as out:
            for chunk in r.iter_content(128*1024):
                size+=len(chunk)
                if size>MAX_BYTES:raise ValueError('Limite dépassée')
                out.write(chunk);h.update(chunk)
    if size!=info['size']:raise ValueError('Taille différente de la notice')
    return h.hexdigest()
def analyze(path,out):
    info=json.loads(subprocess.run(['ffprobe','-v','error','-show_format','-show_streams','-of','json',str(path)],capture_output=True,check=True,timeout=30).stdout)
    duration=float(info['format']['duration'])
    if not math.isfinite(duration) or not 0<duration<=MAX_SECONDS:raise ValueError('Durée hors limite')
    v=next(s for s in info['streams'] if s['codec_type']=='video')
    audio=any(s['codec_type']=='audio' for s in info['streams'])
    # Sample at 4 Hz, letterbox to preserve aspect. Changes are proxies, not semantic cuts.
    raw=subprocess.run(['ffmpeg','-v','error','-i',str(path),'-an','-vf','fps=4,scale=160:120:force_original_aspect_ratio=decrease,pad=160:120:(ow-iw)/2:(oh-ih)/2,format=gray','-t',str(MAX_SECONDS),'-f','rawvideo','pipe:1'],capture_output=True,check=True,timeout=90).stdout
    f=np.frombuffer(raw,np.uint8).reshape(-1,120,160)
    if len(f)<2:raise ValueError('Vidéo non analysable')
    delta=np.abs(np.diff(f.astype(np.int16),axis=0)).mean(axis=(1,2))
    changes=[{'second':(i+1)/4,'delta':round(float(x),2)} for i,x in enumerate(delta) if x>=18]
    n=min(12,len(f));idx=np.linspace(0,len(f)-1,n,dtype=int)
    sheet=Image.new('RGB',(640,150*math.ceil(n/4)),'white');dr=ImageDraw.Draw(sheet)
    for j,k in enumerate(idx):
        x,y=(j%4)*160,(j//4)*150;sheet.paste(Image.fromarray(f[k]).convert('RGB'),(x,y));dr.text((x+4,y+125),f'{k/4:.2f}s',fill='black')
    sheet.save(out/'contact_sheet.jpg',quality=90)
    loudness=None
    if audio:
        from reel_manual_audio import measure
        try:loudness=measure(path)
        except (ValueError,subprocess.SubprocessError):pass
        if loudness:loudness={k:(v if math.isfinite(v) else None) for k,v in loudness.items()}
    return {'duration_s':duration,'width':v['width'],'height':v['height'],'audio_present':audio,'loudness':loudness,
            'samples':len(f),'mean_delta':round(float(delta.mean()),3),'fraction_quasi_static':round(float((delta<1).mean()),4),
            'large_changes_heuristic':changes,'first_3s_changes':sum(c['second']<=3 for c in changes),'human_review':False,
            'retention':None,'views':None,'scope':'Mesures à 4 Hz; variations de pixels, pas détection certaine des coupes ni qualité artistique.'}
def run(seed,out):
    out.mkdir(parents=True,exist_ok=True);rows=[]
    with requests.Session() as s:
        s.headers['User-Agent']=UA
        for i,title in enumerate(seed['files'][:10]):
            folder=out/f'{i+1:02}';folder.mkdir(exist_ok=True)
            row={'title':title,'status':'NON_ANALYSE'}
            try:
                from reel_benchmark_recovery import get_with_retry
                info=get_with_retry(lambda:metadata(s,title))
                row.update(notice=info['descriptionurl'],license=info['extmetadata'].get('LicenseShortName'),license_url=info['extmetadata'].get('LicenseUrl'),artist=info['extmetadata'].get('Artist'))
                with tempfile.TemporaryDirectory() as td:
                    path=Path(td)/'source.webm';row['sha256']=get_with_retry(lambda:download(s,info,path));row.update(analyze(path,folder))
                row['status']='MESURES_TECHNIQUES'
            except (ValueError,KeyError,StopIteration,OSError,requests.RequestException,subprocess.SubprocessError) as e:row['reason']=str(e)
            rows.append(row);(folder/'analysis.json').write_text(json.dumps(row,ensure_ascii=False,indent=2,allow_nan=False))
    result={'scope':seed['scope'],'attempted':len(rows),'technical_count':sum(r['status']=='MESURES_TECHNIQUES' for r in rows),'reels_fully_reviewed':0,'records':rows,'publication_allowed':False}
    (out/'benchmark.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
    print('BENCHMARK_TECHNICAL_COUNT',result['technical_count'])
    if not result['technical_count']:raise RuntimeError('Aucune référence effectivement analysée')
def main():
    a=argparse.ArgumentParser();a.add_argument('--seed',type=Path,required=True);a.add_argument('--out',type=Path,required=True);x=a.parse_args();run(json.loads(x.seed.read_text()),x.out)
if __name__=='__main__':main()
