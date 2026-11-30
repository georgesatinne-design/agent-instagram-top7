"""Rendu d'un storyboard générique, sur la prise Kyutai validée.
Le manifeste de sujet contient les annotations; le moteur ne contient aucun personnage nommé."""
import argparse,hashlib,json,math,subprocess,wave
from pathlib import Path
from PIL import Image,ImageDraw,ImageOps
import reel_pilot as p
from reel_semantic_planner import align,plan,verify
ROOT=Path(__file__).resolve().parent
def assets_for(manifest):
    proofs=json.loads((ROOT/'anecdotes_state'/'preuves_photos'/(manifest['fact_id']+'.json')).read_text(encoding='utf8'))['photos']
    by_hash={x['sha256']:x for x in proofs if x.get('fact_id')==manifest['fact_id'] and x.get('illustration_IA') is False and x.get('pertinence') and x.get('url_commons')}
    rows=[];images={}
    for a in manifest['assets']:
        path=(ROOT/a['path']).resolve();digest=a['sha256']
        if not path.is_relative_to(ROOT) or digest not in by_hash or hashlib.sha256(path.read_bytes()).hexdigest()!=digest:raise ValueError('Archive non justifiée')
        proof=by_hash[digest]
        if not proof.get('licence','').lower().startswith(('domaine public','public domain','cc0')):raise ValueError('Licence archive non compatible')
        with Image.open(path) as src:im=ImageOps.exif_transpose(src).convert('RGB')
        if a['kind']=='character':
            im=p.ink_layer(p.crop(im,a['crop']))
            box=im.getchannel('A').point(lambda v:255 if v>75 else 0).getbbox()
            if box:im=im.crop(box)
        images[a['id']]=im;rows.append({**a,'verified':True,'notice':proof['url_commons']})
    return rows,images
def text(im,s,y,size=72,color=p.INK,width=900):
    if not s:return
    d=ImageDraw.Draw(im);f,lines=p.words(d,s,width,size)
    for i,line in enumerate(lines):d.text((540,y+i*int(f.size*1.1)),line,font=f,fill=color,anchor='mm')
def arrow(d,a,b,u,color):
    x,y=a;xx,yy=b;ex=x+(xx-x)*u;ey=y+(yy-y)*u
    d.line((x,y,ex,ey),fill=color,width=12)
    if u>.95:
        dx=xx-x;dy=yy-y;z=max(1,math.hypot(dx,dy));dx/=z;dy/=z
        d.polygon(((xx,yy),(xx-40*dx+25*dy,yy-40*dy-25*dx),(xx-40*dx-25*dy,yy-40*dy+25*dx)),fill=color)
def draw(shot,sec,images,meta):
    template=shot['template'];ids=shot['assets'];role=shot['role']
    # Le fond suit l'intention, les raccords à deux personnages gardent la même palette.
    bg=p.INK if role=='hook' else p.YELLOW if template=='relationship' else p.CREAM
    fg=p.CREAM if bg==p.INK else p.INK
    im=Image.new('RGBA',(p.W,p.H),bg);d=ImageDraw.Draw(im)
    d.rectangle((0,0,p.W,185),fill=p.INK)
    d.text((52,92),'LE SAVAIS-TU ?',font=p.font(51),fill=p.YELLOW,anchor='lm')
    d.text((52,143),'LES ANECDOTES DU 9e ART',font=p.font(26),fill=p.CREAM,anchor='lm')
    d.text((990,110),'Illyadera',font=p.font(39,True),fill=p.CREAM,anchor='rm')
    progress=p.smooth((sec-shot['start'])/max(.1,shot['end']-shot['start']))
    if template=='archive':
        # Planche entière, puis rapprochement documentaire dans le même plan.
        d.rectangle((35,280,1045,1320),fill=p.INK)
        art=images[ids[0]]
        tile=ImageOps.contain(art,(960,960),Image.Resampling.LANCZOS)
        p.photo(im,tile,(55,300,970,1000),(.5,.5),1+.035*progress)
        d.rounded_rectangle((70,230,1010,375),radius=22,fill=p.YELLOW)
        text(im,shot.get('headline',''),290,82)
        text(im,shot.get('detail',''),1230,44,p.CREAM)
    else:
        text(im,shot.get('headline',''),300,80,fg)
    positions=[];slots=[]
    if template=='hero':positions=[(540,845)];slots=[(850,640)]
    elif template=='pair':
        positions=[(290,805),(790,805)];slots=[(470,575),(470,575)]
        d.polygon(((0,490),(490,490),(550,1180),(0,1180)),fill='#F5E5C5')
        d.polygon(((510,490),(1080,490),(1080,1180),(560,1180)),fill='#FFF8EE')
    elif template=='relationship':
        positions=[(540,630),(290,1080),(790,1080)];slots=[(470,320),(420,300),(420,300)]
        for a,b in ((0,1),(1,2),(2,0)):d.line((*positions[a],*positions[b]),fill=p.INK,width=10)
    if template=='hero' and bg==p.INK:d.rounded_rectangle((60,470,1020,1240),radius=30,fill=p.YELLOW)
    coords={}
    for i,(aid,(x,y),(maxw,maxh)) in enumerate(zip(ids,positions,slots)):
        art=images[aid]
        if template=='pair' and role=='introduction' and i==1 and sec<shot.get('action_at',0):continue
        if template=='pair' and role=='twist' and meta[aid]['subjects']==[shot.get('actor')] and sec<shot['start']+.15:continue
        width=min(maxw,maxh*art.width/art.height)
        # Continuous small movement only on isolated subjects, not the whole layout.
        dy=0 if shot['transition']=='continue' else 12*(1-p.smooth((sec-shot['start'])/.4))
        p.put(im,art,x,y+dy,width)
        d.text((x,y+maxh/2+40),meta[aid]['name'].upper(),font=p.font(38 if template=='pair' else 42),fill=p.INK,anchor='mm')
        for subj in meta[aid]['subjects']:coords[subj]=(x,y)
    action=shot.get('action_at')
    if action is not None and sec>=action:
        u=p.smooth((sec-action)/.55);sym=shot.get('symbol')
        actor=coords.get(shot.get('actor'));target=coords.get(shot.get('target'))
        if sym=='throw' and actor and target:
            x=actor[0]+(target[0]-actor[0])*u;y=600-150*math.sin(math.pi*u)
            p.brick_symbol(im,x,y,.95)
        elif sym=='brick':
            # The punchline stays on screen, not a cut to a disconnected illustration.
            p.brick_symbol(im,540,1190,1.3)
        elif sym=='arrow' and actor and target:
            arrow(d,(actor[0],550),(target[0],550),u,p.INK)
        elif sym=='heart' and actor and target:
            arrow(d,(actor[0],530),(target[0],530),u,'#A62E58')
            x,y=540,565;rr=32;d.ellipse((x-2*rr,y-rr,x,y+rr),fill='#A62E58');d.ellipse((x,y-rr,x+2*rr,y+rr),fill='#A62E58');d.polygon(((x-62,y+12),(x+62,y+12),(x,y+85)),fill='#A62E58')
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
            active=s.get('action_at');key=(s['start'],cap, min(12,int((sec-s['start'])*p.FPS)), int(sec*p.FPS) if s['template']=='archive' else 0,0 if active is None or sec<active else min(20,int((sec-active)*p.FPS)+1))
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
