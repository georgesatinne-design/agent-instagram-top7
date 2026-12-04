"""One source-space camera with continuous, evidence-driven compositions.
No model-produced geometry. Context imagery and editorial records stay distinct.
"""
from functools import lru_cache
from PIL import Image,ImageDraw,ImageFont
from reel_proof_geometry_v13 import ProofTransform
from reel_factory_media import need
W,H=540,960
INK='#21172e';PAPER='#fff1d2';GOLD='#f6cc58';WHITE='#fff9ed';MUTED='#bba8c7'
VIEW=(24,151,447,473)
@lru_cache(maxsize=32)
def font(n,bold=True):
    return ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans'+('-Bold' if bold else '')+'.ttf',n)
def easing(x):
    x=max(0.,min(1.,x));return x*x*(3-2*x)
def lerp(a,b,u):return tuple(x+(y-x)*u for x,y in zip(a,b))
def text(im,s,box,size=28,minimum=16,colour=WHITE,lines=3,bold=True):
    if not s:return
    d=ImageDraw.Draw(im);x,y,w,h=box
    for z in range(size,minimum-1,-1):
        f=font(z,bold);rows=[];line=''
        for word in s.split():
            trial=(line+' '+word).strip()
            if line and d.textlength(trial,font=f)>w:rows.append(line);line=word
            else:line=trial
        rows.append(line);step=int(z*1.22)
        if len(rows)>lines or step*len(rows)>h or max(d.textlength(row,font=f) for row in rows)>w:continue
        yy=y+(h-step*len(rows))/2
        for row in rows:
            d.text((x+(w-d.textlength(row,font=f))/2,yy),row,font=f,fill=colour);yy+=step
        return
    # This is not a silent clipping policy. The complete script and SRT
    # remain in the artifact, and a long unaligned cue is explicitly flagged.
    raise ValueError('Texte hors zone lisible : '+s)
class Stage:
    def __init__(self,story,timeline,images,regions):
        self.story=story;self.timeline=timeline;self.images=images;self.regions=regions;self.duration=timeline[-1]['end']
    def crop(self,shot):
        return tuple(self.regions[shot['region']]['crop']) if 'region' in shot else (0,0,1000,1000)
    @lru_cache(maxsize=192)
    def raster(self,aid,crop,box,angle):
        src=self.images[aid];r=tuple(round(x*n/1000) for x,n in zip(crop,(src.width,src.height,src.width,src.height)))
        return ProofTransform(src.size,r,box,angle).raster(src)
    def image(self,im,shot,box,angle=0,crop=None):
        tile,xy=self.raster(shot['asset'],tuple(round(x) for x in (crop or self.crop(shot))),tuple(round(x,1) for x in box),round(angle,1));im.alpha_composite(tile,xy)
    def state(self,t):
        i=max(i for i,s in enumerate(self.timeline) if s['start']<=t)
        s=self.timeline[i];return i,s,self.story['shots'][s['shot']]
    def picture(self,im,t,i,s,shot):
        k=shot['kind'];local=t-s['start'];u=easing(local/.55);box=VIEW
        prev=self.story['shots'][self.timeline[i-1]['shot']] if i else None
        if k=='context':
            self.image(im,shot,box)
            text(im,'Archive de contexte',(38,609,405,28),16,14,MUTED,1,False)
        elif k in ('detail','panel','page'):
            crop=self.crop(shot)
            if prev and prev.get('asset')==shot['asset'] and k!='page' and prev['kind'] in ('context','detail','panel'):
                # Pull back via the page on wide panel jumps to avoid
                # sweeping through unrelated cropped artwork.
                old=self.crop(prev)
                if old!=crop:
                    if k=='panel' and old!=(0,0,1000,1000):
                        crop=lerp(old,(0,0,1000,1000),easing(local/.24)) if local<.24 else lerp((0,0,1000,1000),crop,easing((local-.24)/.31))
                    else:crop=lerp(old,crop,u)
            if k=='page' and prev and prev['kind']=='result':
                crop=lerp(self.crop(prev),crop,u)
                self.image(im,shot,box,180*(1-u),crop=crop)
            else:self.image(im,shot,box,crop=crop)
            if k=='panel':
                total=sum(x['kind']=='panel' for x in self.story['shots'].values())
                current=sum(self.story['shots'][x['shot']]['kind']=='panel' for x in self.timeline[:i+1])
                d=ImageDraw.Draw(im);d.line((35,637,455,637),fill=MUTED,width=2);d.line((35,637,35+420*current/total,637),fill=GOLD,width=4)
        elif k=='rotate':
            start=s['action_at'];length=min(.72,max(.2,s['end']-start-.08))
            self.image(im,shot,box,180*easing((t-start)/length))
        elif k=='result':
            self.image(im,shot,box,180)
        elif k=='dual':
            self.image(im,shot,(34,151,425,220),0);self.image(im,shot,(34,405,425,220),180)
            text(im,'Première lecture',(34,125,425,24),16,14,GOLD,1)
            text(im,'Deuxième lecture',(34,378,425,24),16,14,GOLD,1)
        elif k in ('document','chronology'):
            # Maintain the opening archive in the frame and reveal its
            # documentary explanation underneath; no invented proof image.
            self.image(im,shot,lerp(box,(24,151,447,322),u))
            if shot.get('secondary')!=shot['asset']:
                second={'asset':shot['secondary']}
                # A contextual source can enter alongside the record, never
                # as an unverified before/after comparison.
                if u>.95:self.image(im,second,(35,478,116,116))
            d=ImageDraw.Draw(im)
            d.line((35,480,454,480),fill=GOLD,width=3)
            if k=='chronology':
                dates=shot['dates'];text(im,'  →  '.join(dates),(163 if shot.get('secondary')!=shot['asset'] else 35,489,285 if shot.get('secondary')!=shot['asset'] else 419,65),37,20,GOLD,2)
                text(im,'Repère documenté',(163 if shot.get('secondary')!=shot['asset'] else 35,555,285 if shot.get('secondary')!=shot['asset'] else 419,32),17,14,MUTED,1,False)
            else:
                text(im,'Archive de contexte',(163 if shot.get('secondary')!=shot['asset'] else 35,489,285 if shot.get('secondary')!=shot['asset'] else 419,80),23,16,MUTED,2,False)
    def frame(self,t,captions=True):
        t=max(0.,min(t,self.duration-.00001));i,s,shot=self.state(t)
        im=Image.new('RGBA',(W,H),INK)
        text(im,'ANECDOTE '+self.story['genre'],(25,109,435,30),18,16,GOLD,1)
        self.picture(im,t,i,s,shot)
        if captions and s['captions']:
            cap=next((c for c in reversed(s['captions']) if c['start']<=t),s['captions'][0])
            text(im,cap['text'],(35,652,419,100),30,18,WHITE,4)
        return im.convert('RGB')
    def audit(self):
        actions=[]
        for i,s in enumerate(self.timeline):
            for c in s['captions']:self.frame(min(s['end']-.001,c['start']+.01))
            for fraction in (0.,.25,.5,.9):self.frame(s['start']+fraction*(s['end']-s['start']))
            shot=self.story['shots'][s['shot']]
            if shot['kind']=='rotate':
                a=s['action_at'];z=min(s['end']-.01,a+.74)
                need(z>a and self.frame(a,False).tobytes()!=self.frame(z,False).tobytes(),'Rotation non exécutée')
                actions.append({'scene':i,'at':a,'kind':'rotation','region':shot['region']})
        return {'scene_count':len(self.timeline),'actions':actions,'word_nodes':0,'artistic_validated':False,'publication_allowed':False}
