"""V8 semantic scene director, independent of title and voice synthesis.
Compile information states to a persistent layer graph, not a slideshow."""
import argparse,json,math
from pathlib import Path
from copy import deepcopy
from functools import lru_cache
from PIL import Image,ImageDraw,ImageOps,ImageFilter,ImageFont
from reel_studio_v7 import W,H,editorial,load_archives,compile_score,sample,encode,digest,need,read,wrap,colour
from reel_recovery import atomic

FAMILIES={'question','evidence','comparison','chronology','constraint','identity','resolution'}
def layer(kind,box,facts,why,**extra):return dict(kind=kind,box=box,facts=facts,why=why,**extra)
def composition(s):
    f=s['family'];facts=s['facts'];a=s['assets'];words=s['labels'];why=s['why']
    need(f in FAMILIES and 1<=len(a)<=2 and 1<=len(words)<=3,'Composition invalide')
    r={}
    def text(key,txt,box,size,color='white',style='sans'):
        r[key]=layer('label',box,facts,why,text=txt,size=size,color=color,style=style,z=5,lines=2)
    def proof(aid,box,crop=None):
        r['proof_'+aid]=layer('archive',box,facts,why,asset=aid,z=2,**({'crop':crop} if crop else {}))
    if f in ('comparison','identity') and len(a)==2:
        for i,k in enumerate(a):proof(k,[42+i*302,250,284,390])
        text('heading',words[0],[42,180,590,70],45,'white','serif')
        for i,w in enumerate(words[1:]):text('tag'+str(i),w,[42+i*302,650,284,80],38,'gold' if i==0 else 'white')
    elif f=='constraint':
        proof(a[0],[42,185,590,385])
        text('heading',words[0],[42,578,590,58],37,'blue')
        if len(words)>1:
            text('blocked',words[1],[42,644,590,90],57,'white','serif')
            r['strike']=layer('strike',[88,685,498,12],facts,why,z=6,color='gold')
    elif f=='chronology':
        proof(a[0],[42,275,590,400]);text('heading',words[0],[42,180,590,82],68,'gold','serif')
        if len(words)>1:text('detail',words[1],[42,681,590,75],35)
    elif f=='resolution':
        proof(a[0],[42,180,590,405]);text('heading',words[0],[42,594,590,82],65,'gold','serif')
        if len(words)>1:text('detail',words[1],[42,682,590,72],34)
    else:
        proof(a[0],[42,250,590,425],s.get('crop'))
        text('heading',words[0],[42,178,590,72],48,'white','serif')
        if len(words)>1:text('detail',words[1],[42,681,590,75],44,'gold','serif')
    return r

def visual_score(d,semantic):
    d=deepcopy(d);need(len(semantic['units'])==len(d['beats']),'Partition incomplète')
    current={};known=set();audit=[]
    for i,(beat,states) in enumerate(zip(d['beats'],semantic['units'])):
        known.update(beat['facts']);ops=[];last=-1
        need(1<=len(states)<=3,'Nombre d’états excessif')
        for n,s in enumerate(states):
            at=s['at'];need(0<=at<.9 and at>last,'Ordre des états');last=at
            need(set(s['facts'])<=known,'Révélation prématurée')
            for aid in s['assets']:need(set(d['assets'][aid]['facts'])<=known,'Archive prématurée')
            desired={k+'_'+str(i)+'_'+str(n) if v['kind']=='label' else k:v for k,v in composition(s).items()}
            for k in current.keys()-desired.keys():ops.append(dict(id=k,op='remove',at=at,duration=.18,why='Fin de fonction informative'))
            for k,v in desired.items():
                if k not in current:ops.append(dict(id=k,op='add',at=at,duration=0 if i==n==0 else .30,layer=v,why=s['why']))
                elif current[k]!=v:ops.append(dict(id=k,op='change',at=at,duration=.35,set=v,why=s['why']))
            current=desired;audit.append(dict(unit=i+1,at=at,family=s['family'],why=s['why'],facts=s['facts'],assets=s['assets']))
        beat['ops']=ops;beat['focus']='proof_'+states[-1]['assets'][0]
    editorial(d);return d,audit

class Stage:
    def __init__(self,images,tracks,timed):
        self.images=images;self.tracks=tracks;self.timed=timed
        self.backgrounds={a:Image.blend(ImageOps.fit(im,(W,H)).filter(ImageFilter.GaussianBlur(24)),Image.new('RGB',(W,H),(15,23,32)),.86) for a,im in images.items()}
    @lru_cache(maxsize=150)
    def tile(self,aid,crop,w,h):
        im=self.images[aid]
        if crop:
            x,y,z,t=crop;im=im.crop((round(x*im.width),round(y*im.height),round(z*im.width),round(t*im.height)))
        return ImageOps.contain(im,(w,h),Image.Resampling.LANCZOS)
    @lru_cache(maxsize=100)
    def face(self,size,style):return ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVu'+('Serif' if style=='serif' else 'Sans')+'-Bold.ttf',size)
    def text(self,draw,l,x,y,w,h):
        for size in range(l['size'],18,-2):
            f=self.face(size,l.get('style','sans'));lines=[];row=''
            for word in l['text'].split():
                v=(row+' '+word).strip()
                if row and draw.textlength(v,font=f)>w-8:lines.append(row);row=word
                else:row=v
            lines.append(row);step=round(size*1.12)
            if len(lines)<=2 and step*len(lines)<=h and max(draw.textlength(v,font=f) for v in lines)<=w-8:break
        else:raise ValueError('Texte hors composition : '+l['text'])
        yy=y+(h-step*len(lines))//2
        for line in lines:draw.text((x+(w-draw.textlength(line,font=f))/2,yy),line,font=f,fill=colour(l['color']));yy+=step
    def frame(self,t,captions=True):
        layers=sorted((l for track in self.tracks.values() if (l:=sample(track,t)) and l.get('alpha',1)>.001),key=lambda l:l.get('z',0))
        primary=next((l['asset'] for l in layers if l['kind']=='archive'),next(iter(self.images)))
        im=self.backgrounds[primary].copy().convert('RGBA')
        for l in layers:
            x,y,w,h=map(round,l['box']);w=max(w,1);h=max(h,1);alpha=l.get('alpha',1)
            overlay=Image.new('RGBA',(W,H));draw=ImageDraw.Draw(overlay)
            if l['kind']=='archive':
                tile=self.tile(l['asset'],tuple(l.get('crop',[])),w,h);xx=x+(w-tile.width)//2;yy=y+(h-tile.height)//2
                draw.rectangle((xx-6,yy-6,xx+tile.width+6,yy+tile.height+6),fill='#e9dfc4');overlay.paste(tile,(xx,yy))
            elif l['kind']=='label':self.text(draw,l,x,y,w,h)
            elif l['kind']=='strike':draw.line((x,y+h//2,x+round(w*alpha),y+h//2),fill='#f2c65c',width=6)
            if alpha<1:overlay.putalpha(overlay.getchannel('A').point(lambda a:round(a*alpha)))
            im=Image.alpha_composite(im,overlay)
        if captions:
            row=next((b for b in reversed(self.timed) if b['start']<=t),self.timed[0]);cap=next((c for c in reversed(row['captions']) if c['start']<=t),None)
            if cap:
                draw=ImageDraw.Draw(im);f,lines=wrap(draw,cap['text'],31,555,2);step=round(f.size*1.2);height=step*len(lines)+18
                draw.rounded_rectangle((42,817-height//2,632,817+height//2),radius=13,fill=(9,14,20,245))
                yy=817-height//2+6
                for txt in lines:draw.text(((674-draw.textlength(txt,font=f))/2,yy),txt,font=f,fill='#fffaf0');yy+=step
        return im.convert('RGB')

def main():
    p=argparse.ArgumentParser();p.add_argument('--dossier',type=Path,required=True);p.add_argument('--semantic',type=Path,required=True);p.add_argument('--reuse',type=Path,required=True);p.add_argument('--out',type=Path,required=True);x=p.parse_args()
    out=x.out;out.mkdir(parents=True,exist_ok=True)
    d,audit=visual_score(read(x.dossier),read(x.semantic));images,evidence=load_archives(d)
    prior=read(x.reuse/'delivery.json');timeline=read(x.reuse/'timeline.json');timed=timeline['beats']
    need(prior['sha256']==digest(x.reuse/'film_studio_v7.mp4'),'Master de référence altéré')
    need([b['text'] for b in d['beats']]==[b['text'] for b in timed],'Scénario différent')
    candidates=[p for p in x.reuse.glob('voice_*/voice.wav') if digest(p)==timeline['voice']['voice_sha256']]
    need(candidates,'Prise vocale exacte absente')
    tracks,events=compile_score(d,timed);stage=Stage(images,tracks,timed)
    atomic(out/'visual_score.json',{'origin':read(x.semantic)['origin'],'decisions':audit,'events':events,'publication_allowed':False})
    atomic(out/'sources.json',evidence)
    for i,b in enumerate(timed):
        for j,q in enumerate((0,.25,.5,.75,.98)):stage.frame(b['start']+q*(b['end']-b['start'])).save(out/f'scene_{i+1}_{j}.jpg',quality=90)
    meta=encode(stage,candidates[0],prior['duration'],out);target=out/'film_studio_v8.mp4';(out/'film_studio_v7.mp4').replace(target)
    from shutil import copy2
    copy2(x.reuse/'captions.srt',out/'captions.srt')
    atomic(out/'delivery.json',{'duration':prior['duration'],'sha256':digest(target),'export':meta,'voice':prior['voice'],'comparison':'même scénario, même prise vocale, nouvelles compositions','artistic_validated':False,'publication_allowed':False})
if __name__=='__main__':main()
