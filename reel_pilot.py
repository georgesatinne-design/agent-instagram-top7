"""Pilote motion comic de Krazy Kat. Jamais de publication Buffer.
Archives identifiées et vérifiées, recadrages documentaires, typographie animée.
Deux voix de synthèse alternatives, sans clonage ni retour vers Piper.
"""
from pathlib import Path
import argparse,hashlib,math,subprocess,wave,json
import numpy as np
from PIL import Image,ImageDraw,ImageFont,ImageOps
from functools import lru_cache

ROOT=Path(__file__).resolve().parent
W,H,FPS=1080,1920,30
INK='#30143F';YELLOW='#FFDE32';CREAM='#FFF8EE'
SCRIPT=[
 ("Une brique pour dire je t'aime ?", "Une brique pour dire je t'aime ?"),
 ("Dans Krazy Kat, Ignatz lance des briques au chat.", "Dans Krézi Kat, Ignats lance des briques au chat."),
 ("Mais Krazy y voit une déclaration d'amour.", "Mais Krézi y voit une déclaration d'amour."),
 ("Et le policier Offisa Pup essaie d'arrêter Ignatz.", "Et le policier Offissa Peup essaie d'arrêter Ignats."),
 ("Un drôle de triangle amoureux, non ?", "Un drôle de triangle amoureux, non ?")]
SOURCES=[
 ('4f9f601ca95930e0777242','589de12952804d8d5819dc109c5adc5972f5d9b03e4f52e1e76739ac99013b82'),
 ('2ad8638eb7468f51b4daed','8dcb5f05b50d5ea0fe8b4b58254759a3dd31396d872e751b10e1d8e02604eb26'),
 ('6f8f785433dd75e6210b90','e1dcdadba4bd7ed1e22952d3efa73633eccdc3b7d2eb455b529ca1f3bdcea04d')]
@lru_cache(maxsize=24)
def font(size,italic=False):
    return ImageFont.truetype('/usr/share/fonts/truetype/dejavu/'+('DejaVuSerif-Italic.ttf' if italic else 'DejaVuSans-Bold.ttf'),size)
def load():
    result=[]
    for name,digest in SOURCES:
        p=ROOT/'anecdotes_state/photos_authentiques/actifs_v5'/(name+'.jpg')
        if hashlib.sha256(p.read_bytes()).hexdigest()!=digest:raise ValueError('Archive modifiée')
        with Image.open(p) as im:result.append(ImageOps.exif_transpose(im).convert('RGB'))
    return result
def crop(im,box):
    a,b,c,d=box
    return im.crop((round(a*im.width),round(b*im.height),round(c*im.width),round(d*im.height)))
def ink_layer(im):
    # Isoler l'encre existante du papier. Aucun trait n'est inventé ni complété.
    g=np.asarray(im.convert('L'),dtype=np.float32)
    alpha=np.clip((220-g)/150,0,1)*255
    out=Image.new('RGBA',im.size,(48,20,63,255));out.putalpha(Image.fromarray(alpha.astype('uint8'),'L'))
    return out
def smooth(t):
    t=max(0.,min(1.,t))
    return t*t*(3-2*t)
def float_layer(src,size,center,scale):
    """Transformation inverse unique, coordonnées flottantes, interpolation bicubique.
    Aucun redimensionnement de l'image précédente, aucune quantification du mouvement."""
    cx,cy=center
    return src.transform(size,Image.Transform.AFFINE,(1/scale,0,src.width/2-cx/scale,0,1/scale,src.height/2-cy/scale),resample=Image.Resampling.BICUBIC)
def put(im,art,x,y,width):
    layer=float_layer(art,(W,H),(x,y),width/art.width)
    im.alpha_composite(layer)
def photo(im,art,box,center=(.5,.5),zoom=1):
    x,y,w,h=box
    scale=max(w/art.width,h/art.height)*zoom
    cx,cy=center
    # Recadrage direct de l'original à la taille finale.
    tile=art.transform((w,h),Image.Transform.AFFINE,(1/scale,0,cx*art.width-w/(2*scale),0,1/scale,cy*art.height-h/(2*scale)),resample=Image.Resampling.BICUBIC,fillcolor=CREAM)
    im.paste(tile,(x,y))
def words(draw,text,width,size=72):
    for sz in range(size,39,-2):
        f=font(sz);lines=[];current=''
        for word in text.split():
            test=(current+' '+word).strip()
            if draw.textlength(test,font=f)>width and current:lines.append(current);current=word
            else:current=test
        if current:lines.append(current)
        if len(lines)<=3 and all(draw.textlength(l,font=f)<=width for l in lines):return f,lines
    raise ValueError('Texte hors zone')
def subtitle(im,text):
    d=ImageDraw.Draw(im);f,lines=words(d,text,840,62);h=f.size*1.25
    top=1390-len(lines)*h/2
    d.rounded_rectangle((50,int(top-28),950,int(top+len(lines)*h+30)),radius=28,fill=INK)
    for i,line in enumerate(lines):d.text((500,int(top+i*h)),line,font=f,fill=CREAM,anchor='mt')
def title(im,text,x,y,size,color=INK,anchor='mm'):
    ImageDraw.Draw(im).text((int(x),int(y)),text,font=font(size),fill=color,anchor=anchor)
def make_assets(arts):
    # Coordonnées choisies en examinant les trois planches originales.
    return {'cat':ink_layer(crop(arts[0],(.16,.103,.293,.177))),
            'mouse':ink_layer(crop(arts[0],(.300,.122,.337,.164))),
            'cop':ink_layer(crop(arts[0],(.473,.250,.585,.317))),
            'love':crop(arts[2],(.045,.788,.535,.936)),
            'brick':crop(arts[1],(.03,.025,.32,.28)),
            'signature':crop(arts[1],(.375,.948,.65,.99))}
def brick_symbol(im,x,y,scale=1):
    # Pictogramme explicatif, pas une reconstruction d'une case.
    d=ImageDraw.Draw(im);w=200*scale;h=105*scale
    d.rounded_rectangle((x-w/2,y-h/2,x+w/2,y+h/2),radius=round(11*scale),fill=YELLOW,outline=INK,width=5)
    d.line((x-w/2,y,x+w/2,y),fill=INK,width=5)
    for xx in (x-w/6,x+w/6):d.line((xx,y-h/2,xx,y),fill=INK,width=4)
    d.line((x,y,x,y+h/2),fill=INK,width=4)
def frame(arts,assets,scene,t,text):
    e=smooth(t);enter=smooth(t*5)
    im=Image.new('RGBA',(W,H),CREAM);d=ImageDraw.Draw(im)
    if scene==0:
        # Accroche typographique, apparition du symbole et de la vraie silhouette.
        d.rectangle((0,0,W,H),fill=INK)
        d.polygon(((0,160),(1080,0),(1080,1110),(0,1280)),fill=YELLOW)
        title(im,'UNE BRIQUE',540,350,112)
        title(im,'POUR DIRE',540,510,90)
        brick_symbol(im,540,710+125*(1-enter),1.5)
        # Encre sur papier, pas de fausse animation faciale.
        d.rectangle((95,840,985,1250),fill=CREAM)
        put(im,assets['cat'],540+42*e,1040,480)
        title(im,"JE T'AIME ?",540,1525,85,YELLOW)
    elif scene==1:
        # Deux personnages d'archives distincts, un diagramme qui se construit.
        title(im,'IGNATZ',235,350,72)
        title(im,'KRAZY',800,920,72)
        put(im,assets['mouse'],235,570,340)
        put(im,assets['cat'],780,1090,440)
        # Trajectoire schématique explicitement séparée des dessins.
        d=ImageDraw.Draw(im)
        for i in range(13):
            p=i/12
            if p<=e:
                x=310+440*p;y=655+230*p-130*math.sin(math.pi*p)
                d.ellipse((x-6,y-6,x+6,y+6),fill=INK)
        brick_symbol(im,310+440*e,655+230*e-130*math.sin(math.pi*e),.7)
    elif scene==2:
        # Rupture: une case réelle en grand, le mot-clé comme ponctuation.
        d.rectangle((0,0,W,H),fill=INK)
        photo(im,assets['love'],(0,160,1080,920),(.5,.52),1.03+.09*e)
        d=ImageDraw.Draw(im);d.polygon(((0,1020),(1080,930),(1080,1320),(0,1410)),fill=YELLOW)
        title(im,'AMOUR',540,1170,155)
    elif scene==3:
        # Montage en opposition : police à gauche, souris à droite.
        d.polygon(((0,0),(880,0),(470,1320),(0,1320)),fill=YELLOW)
        put(im,assets['cop'],300+100*(1-enter),720,490)
        put(im,assets['mouse'],810,1030,330)
        title(im,'OFFISA PUP',400,300,75)
        title(im,'IGNATZ',800,820,65)
        d=ImageDraw.Draw(im)
        d.line((450,580,680,850),fill=INK,width=10)
        d.polygon(((680,850),(607,818),(657,773)),fill=INK)
    else:
        # Synthèse visuelle triangulaire, pas une nouvelle page de carrousel.
        d.rectangle((0,0,W,H),fill=YELLOW)
        positions=[(540,480),(235,1050),(835,1050)]
        for a,b in ((0,1),(1,2),(2,0)):
            x,y=positions[a];xx,yy=positions[b]
            d.line((x,y,x+(xx-x)*e,y+(yy-y)*e),fill=INK,width=8)
        for label,key,(x,y) in zip(('KRAZY','IGNATZ','OFFISA PUP'),('cat','mouse','cop'),positions):
            d.ellipse((x-175,y-175,x+175,y+175),fill=CREAM,outline=INK,width=5)
            put(im,assets[key],x,y,260)
            title(im,label,x,y+210,44)
    # Identité discrète et stable, aucun bandeau répétitif.
    d=ImageDraw.Draw(im);d.rounded_rectangle((56,95,355,165),radius=16,fill=INK)
    d.text((76,130),'Illyadera',font=font(43,True),fill=CREAM,anchor='lm')
    if scene!=0:subtitle(im,text)
    return im.convert('RGB')
def voice_segments(engine,out):
    import torch
    torch.set_num_threads(2)
    if engine=='kokoro':
        from kokoro import KPipeline
        pipeline=KPipeline(lang_code='f',device='cpu')
        def render(text):
            chunks=[np.asarray(r.audio.detach().cpu() if hasattr(r.audio,'detach') else r.audio,dtype=np.float32) for r in pipeline(text,voice='ff_siwis',speed=1.02) if r.audio is not None]
            return np.concatenate(chunks),24000
    elif engine=='chatterbox':
        from chatterbox.mtl_tts import ChatterboxMultilingualTTS
        model=ChatterboxMultilingualTTS.from_pretrained(device='cpu')
        def render(text):
            y=model.generate(text,language_id='fr',exaggeration=.45,cfg_weight=.45)
            return y.detach().cpu().numpy().reshape(-1),model.sr
    else:raise ValueError('Moteur non approuvé')
    tracks=[]
    for i,(_,spoken) in enumerate(SCRIPT):
        samples,rate=render(spoken)
        samples=np.asarray(samples,dtype=np.float32).reshape(-1)
        if not np.isfinite(samples).all() or len(samples)<rate*.7 or np.max(np.abs(samples))<.005:raise ValueError('Voix invalide')
        # Supprimer les silences de début/fin uniquement, sans découper la phrase.
        limit=max(.002,float(np.max(np.abs(samples)))*.018)
        nz=np.flatnonzero(np.abs(samples)>limit)
        if len(nz):samples=samples[max(0,nz[0]-int(rate*.04)):min(len(samples),nz[-1]+int(rate*.12)+1)]
        samples=samples/max(1.,float(np.max(np.abs(samples))))
        raw=out/f'{i}.wav'
        with wave.open(str(raw),'wb') as f:
            f.setnchannels(1);f.setsampwidth(2);f.setframerate(rate);f.writeframes((samples*30000).astype('<i2').tobytes())
        pcm=out/f'{i}_48.wav'
        subprocess.run(['ffmpeg','-v','error','-y','-i',str(raw),'-af','highpass=f=70,loudnorm=I=-16:TP=-2:LRA=8','-ar','48000','-ac','1','-c:a','pcm_s16le',str(pcm)],check=True,timeout=60)
        with wave.open(str(pcm),'rb') as f:voice=f.readframes(f.getnframes())
        n=math.ceil((len(voice)/2/48000+.14)*FPS)
        tracks.append((voice,n))
    return tracks
def produce(engine,out):
    out.mkdir(parents=True,exist_ok=True)
    arts=load();assets=make_assets(arts);tracks=voice_segments(engine,out)
    sound=out/'voice.wav'
    with wave.open(str(sound),'wb') as w:
        w.setnchannels(1);w.setsampwidth(2);w.setframerate(48000)
        for audio,n in tracks:w.writeframes(audio+b'\0'*(n*3200-len(audio)))
    proc=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i','pipe:0','-i',str(sound),'-c:v','libx264','-preset','veryfast','-crf','20','-pix_fmt','yuv420p','-c:a','aac','-b:a','160k','-movflags','+faststart',str(out/'pilote.mp4')],stdin=subprocess.PIPE)
    try:
        for i,(_,n) in enumerate(tracks):
            for j in range(n):
                im=frame(arts,assets,i,j/max(1,n-1),SCRIPT[i][0])
                proc.stdin.write(im.tobytes())
        proc.stdin.close()
        if proc.wait(timeout=120):raise RuntimeError('Encodage échoué')
    finally:
        if proc.poll() is None:proc.kill();proc.wait()
    meta={'engine':engine,'frames':sum(n for _,n in tracks),'duration':sum(n for _,n in tracks)/FPS,'fps':FPS,'source_hashes':[x[1] for x in SOURCES],'publication':False}
    (out/'pilot.json').write_text(json.dumps(meta,indent=2))
    print('PILOTE_MOTION_COMIC',meta)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--engine',choices=['kokoro','chatterbox'],required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();produce(a.engine,a.out)
