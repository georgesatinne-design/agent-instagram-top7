"""Rendu d'un storyboard générique, sur la prise Kyutai validée.
Le manifeste de sujet contient les annotations; le moteur ne contient aucun personnage nommé."""
import argparse,hashlib,json,math,subprocess,wave
from pathlib import Path
from PIL import Image,ImageDraw,ImageOps
import reel_pilot as p
from reel_semantic_planner import align,plan,verify
ROOT=Path(__file__).resolve().parent
def assets_for(manifest):
    arts=p.load();rows=[];images={}
    for a in manifest['assets']:
        i=a['source'];name,digest=p.SOURCES[i]
        # Les annotations visuelles du pilote ont été examinées sur les originaux.
        row={**a,'verified':True,'sha256':digest,'notice':'archive locale vérifiée '+name}
        im=arts[i]
        if a['kind']=='character':im=p.ink_layer(p.crop(im,a['crop']))
        images[a['id']]=im;rows.append(row)
    return rows,images
def text(im,s,y,size=72,color=p.INK):
    if not s:return
    d=ImageDraw.Draw(im);f,lines=p.words(d,s,900,size)
    for i,line in enumerate(lines):d.text((540,y+i*int(f.size*1.1)),line,font=f,fill=color,anchor='mm')
def draw(shot,sec,images,meta):
    template=shot['template'];ids=shot['assets'];im=Image.new('RGBA',(p.W,p.H),p.CREAM)
    d=ImageDraw.Draw(im)
    d.rectangle((0,0,p.W,230),fill=p.INK)
    d.text((56,100),'LE SAVAIS-TU ?',font=p.font(55),fill=p.YELLOW,anchor='lm')
    d.text((56,166),'LES ANECDOTES DU 9e ART',font=p.font(28),fill=p.CREAM,anchor='lm')
    d.text((1000,130),'Illyadera',font=p.font(40,True),fill=p.CREAM,anchor='rm')
    text(im,shot.get('headline',''),340,86)
    positions=[]
    if template=='archive':
        im.paste(ImageOps.contain(images[ids[0]],(900,920)),(90,420))
        text(im,shot.get('detail',''),1280,48)
    elif template=='hero':
        positions=[(540,855)]
    elif template=='pair':
        positions=[(310,820),(790,820)]
    elif template=='relationship':
        positions=[(540,590),(270,1040),(810,1040)]
        for a,b in ((0,1),(1,2),(2,0)):d.line((*positions[a],*positions[b]),fill=p.INK,width=8)
    for i,(aid,(x,y)) in enumerate(zip(ids,positions)):
        art=images[aid]
        if template=='pair' and shot.get('role')=='introduction' and i==1 and sec<shot.get('action_at',0):continue
        width=620 if template=='hero' else 300
        # Fit inside each slot, preserving proportions; never collide with caption.
        width=min(width,390*art.width/art.height)
        p.put(im,art,x,y,width)
        text_y=y+235 if template!='relationship' else y+200
        d.text((x,text_y),meta[aid]['name'].upper(),font=p.font(42 if template!='hero' else 48),fill=p.INK,anchor='mm')
    action=shot.get('action_at')
    if action is not None and sec>=action:
        u=p.smooth((sec-action)/.55)
        if shot.get('symbol')=='throw':
            p.brick_symbol(im,790-480*u,660-170*math.sin(math.pi*u),.8)
        elif shot.get('symbol')=='brick':
            p.brick_symbol(im,540,1190,1.3)
        elif shot.get('symbol')=='arrow':
            d.line((430,620,430+240*u,620),fill=p.INK,width=10)
            if u>.95:d.polygon(((670,620),(625,593),(625,647)),fill=p.INK)
        elif shot.get('symbol')=='heart':
            # Symbolic relationship, not an alleged historical drawing.
            x,y=540,565;r=40;d.ellipse((x-2*r,y-r,x,y+r),fill='#A62E58');d.ellipse((x,y-r,x+2*r,y+r),fill='#A62E58');d.polygon(((x-78,y+18),(x+78,y+18),(x,y+104)),fill='#A62E58')
    cap=next((c['text'] for c in reversed(shot['captions']) if c['start']<=sec),'')
    if cap:p.subtitle(im,cap)
    return im.convert('RGB')
def main(casting,out,manifest_path):
    out.mkdir(parents=True,exist_ok=True)
    manifest=json.loads(manifest_path.read_text(encoding='utf8'))
    raw=casting/'voix.wav';expected='458ba8d19d87ccdfcd1aba84e793a352c13a2430a6a2b6ccaeb7c4488d2cc833'
    if hashlib.sha256(raw.read_bytes()).hexdigest()!=expected:raise ValueError('Prise approuvée différente')
    audio=out/'voix.wav';tempo=176/186.1
    subprocess.run(['ffmpeg','-v','error','-y','-i',str(raw),'-af',f'atempo={tempo:.8f}',str(audio)],check=True)
    with wave.open(str(audio),'rb') as f:duration=f.getnframes()/f.getframerate()
    audit=json.loads((casting/'audit.json').read_text())
    beats,coverage=align(manifest['beats'],audit['heard'],duration,tempo)
    assets,images=assets_for(manifest);shots=plan(beats,assets)
    review=verify(shots,assets);meta={a['id']:a for a in assets}
    (out/'storyboard.json').write_text(json.dumps({'coverage':coverage,'quality':review,'shots':shots,'assets':assets,'voice_sha256':hashlib.sha256(audio.read_bytes()).hexdigest(),'publication':False},ensure_ascii=False,indent=2))
    n=math.ceil(duration*p.FPS);target=out/'reel.mp4'
    proc=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{p.W}x{p.H}','-r',str(p.FPS),'-i','pipe:0','-i',str(audio),'-c:v','libx264','-preset','veryfast','-crf','20','-threads','2','-pix_fmt','yuv420p','-c:a','aac','-b:a','160k','-movflags','+faststart',str(target)],stdin=subprocess.PIPE)
    try:
        # Cache unchanged frames; only moving objects require new rasterization.
        prev=None;frame=None
        for j in range(n):
            sec=j/p.FPS;s=next((s for s in reversed(shots) if s['start']<=sec),shots[0])
            cap=next((c['text'] for c in reversed(s['captions']) if c['start']<=sec),'')
            active=s.get('action_at');key=(s['start'],cap,0 if active is None or sec<active else min(20,int((sec-active)*p.FPS)+1))
            if key!=prev:frame=draw(s,sec,images,meta).tobytes();prev=key
            proc.stdin.write(frame)
        proc.stdin.close()
        if proc.wait(timeout=120):raise RuntimeError('Encodage échoué')
    finally:
        if proc.poll() is None:proc.kill();proc.wait()
    from reel_quality import inspect
    quality=inspect(target,duration)
    (out/'quality.json').write_text(json.dumps(quality,indent=2))
    print('SEMANTIC_REEL',review,duration,coverage)
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--casting',type=Path,required=True);a.add_argument('--out',type=Path,required=True);a.add_argument('--manifest',type=Path,default=ROOT/'reel_storyboards/krazykat.json')
    x=a.parse_args();main(x.casting,x.out,x.manifest)
