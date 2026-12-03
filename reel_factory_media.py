"""Verified archive IO and final video encoding; no creative decisions."""
import math,json,subprocess
from pathlib import Path
from PIL import Image,ImageOps
from reel_recovery import sha
ROOT=Path(__file__).resolve().parent
def need(ok,msg):
    if not ok:raise ValueError(msg)
def read(p):return json.loads(Path(p).read_text(encoding='utf8'))
def archives(row,root):
    images={}
    for a in row['archives']:
        p=(root/a['path']).resolve()
        need(p.is_relative_to(root.resolve()) and p.is_file() and sha(p)==a['sha256'],'Archive non authentifiée')
        need(a['licence'].lower().startswith(('domaine public','public domain','cc0')),'Droits non admissibles')
        with Image.open(p) as im:images[a['id']]=ImageOps.exif_transpose(im).convert('RGB')
    return images
def regions(row,root):
    p=root/'reel_reference/creative_briefs_v2.json';result={}
    if not p.is_file():return result
    for b in read(p)['briefs']:
        if b['fact_id']!=row['id']:continue
        hashes={x['id']:x['sha256'] for x in b['assets']}
        for key,r in b['regions'].items():
            matches=[a['id'] for a in row['archives'] if a['sha256']==hashes.get(r['asset'])]
            if not matches:continue
            box=[round(x*1000) for x in r['box']]
            if not (0<=box[0]<box[2]<=1000 and 0<=box[1]<box[3]<=1000):continue
            claims=[c['text'] for c in b['claims'] if key in c['regions']]
            if claims:result[key]={'asset':matches[0],'crop':box,'rotatable':r.get('rotatable') is True,'claims':claims}
    return result
def encode(cinema,voice,duration,out):
    dst=out/'film_cinema.mp4';tmp=out/'encoding.mp4'
    proc=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','540x960','-r','30','-i','pipe:0','-i',str(voice),'-map','0:v','-map','1:a','-vf','scale=1080:1920:flags=lanczos','-af','loudnorm=I=-15:TP=-1.5:LRA=9','-c:v','libx264','-preset','veryfast','-crf','19','-maxrate','18M','-bufsize','36M','-profile:v','high','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-threads','3','-pix_fmt','yuv420p','-c:a','aac','-ar','48000','-ac','2','-b:a','256k','-movflags','+faststart',str(tmp)],stdin=subprocess.PIPE)
    try:
        for i in range(math.ceil(duration*30)):proc.stdin.write(cinema.frame(i/30).tobytes())
        proc.stdin.close();need(proc.wait(timeout=180)==0,'Encodage échoué')
    finally:
        if proc.poll() is None:proc.kill();proc.wait()
    meta=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(tmp)],timeout=30))
    v=next(s for s in meta['streams'] if s['codec_type']=='video');a=next(s for s in meta['streams'] if s['codec_type']=='audio')
    need(v['width']==1080 and v['height']==1920 and v['r_frame_rate']=='30/1' and a['channels']==2 and abs(float(meta['format']['duration'])-duration)<.3,'Export invalide')
    subprocess.run(['ffmpeg','-v','error','-xerror','-i',str(tmp),'-f','null','-'],check=True,timeout=120)
    tmp.replace(dst);return dst,meta
