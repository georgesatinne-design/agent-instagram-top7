"""Composable camera and documentary actions. No template of accumulating words.
Every raster is an authentic local source. Only documentary labels are vectors.
"""
from functools import lru_cache
import math
from PIL import Image,ImageDraw,ImageFont
from reel_proof_geometry_v13 import ProofTransform
from reel_factory_media import need
W,H=540,960
INK='#21172e';PAPER='#fff1d2';GOLD='#f6cc58';WHITE='#fff9ed';MUTED='#bba8c7'
@lru_cache(maxsize=32)
def font(n,bold=True):
    return ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans'+('-Bold' if bold else '')+'.ttf',n)
def easing(x):
    x=max(0.,min(1.,x));return x*x*(3-2*x)
def lerp(a,b,u):return tuple(x+(y-x)*u for x,y in zip(a,b))
def text(im,s,box,size=28,minimum=18,colour=WHITE,lines=2,bold=True):
    if not s:return
    d=ImageDraw.Draw(im);x,y,w,h=box
    for z in range(size,minimum-1,-1):
        f=font(z,bold);rows=[];line=''
        for word in s.split():
            trial=(line+' '+word).strip()
            if line and d.textlength(trial,font=f)>w:rows.append(line);line=word
            else:line=trial
        rows.append(line);step=int(z*1.2)
        if len(rows)>lines or step*len(rows)>h or max(d.textlength(row,font=f) for row in rows)>w:continue
        yy=y+(h-step*len(rows))/2
        for row in rows:
            d.text((x+(w-d.textlength(row,font=f))/2,yy),row,font=f,fill=colour);yy+=step
        return
    raise ValueError('Texte illisible : '+s)
class Stage:
    def __init__(self,story,timeline,images,regions):
        self.story=story;self.timeline=timeline;self.images=images;self.regions=regions;self.duration=timeline[-1]['end']
    def crop(self,shot):
        return tuple(self.regions[shot['region']]['crop']) if 'region' in shot else (0,0,1000,1000)
    @lru_cache(maxsize=192)
    def raster(self,aid,crop,box,angle):
        src=self.images[aid];r=tuple(round(x*n/1000) for x,n in zip(crop,(src.width,src.height,src.width,src.height)))
        tr=ProofTransform(src.size,r,box,angle);tile,xy=tr.raster(src);return tile,xy
    def image(self,im,shot,box,angle=0,crop=None):
        tile,xy=self.raster(shot['asset'],tuple(round(x) for x in (crop or self.crop(shot))),tuple(round(x,1) for x in box),round(angle,1))
        im.alpha_composite(tile,xy)
    def state(self,t):
        i=max(i for i,s in enumerate(self.timeline) if s['start']<=t)
        scene=self.timeline[i];shot=self.story['shots'][scene['shot']]
        return i,scene,shot
    def picture(self,im,t,i,s,shot):
        k=shot['kind'];box=(24,155,443,480)
        local=t-s['start'];duration=s['end']-s['start']
        if k=='context':
            self.image(im,shot,box)
            text(im,'Archive de contexte',(38,609,405,28),16,14,MUTED,1,False)
        elif k=='detail':
            # Camera approach only when a source detail is selected. Maintain
            # composition if it is the prelude to a physical transformation.
            prev=self.story['shots'][self.timeline[i-1]['shot']] if i else None
            if prev and prev.get('asset')==shot.get('asset') and prev['kind'] in ('context','detail') and self.crop(prev)!=self.crop(shot):
                crop=lerp(self.crop(prev),self.crop(shot),easing(local/.45))
            else:crop=self.crop(shot)
            self.image(im,shot,box,crop=crop)
        elif k=='rotate':
            a=s['action_at'];angle=180*easing((t-a)/.65)
            self.image(im,shot,box,angle)
        elif k=='result':
            self.image(im,shot,box,180)
        elif k=='dual':
            u=easing(local/.55);self.image(im,shot,lerp(box,(35,395,415,230),u),180)
            layer=Image.new('RGBA',(W,H));self.image(layer,shot,(35,145,415,225))
            layer.putalpha(layer.getchannel('A').point(lambda a:round(a*u)));im.alpha_composite(layer)
            if u>.95:
                text(im,'Première lecture',(35,126,415,25),16,14,GOLD,1)
                text(im,'Deuxième lecture',(35,374,415,25),16,14,GOLD,1)
    def document(self,im,t,s):
        # Not a photo or artwork: explicit documentary relation. One meaningful
        # directional connection, with exact source-derived labels.
        d=ImageDraw.Draw(im);u=easing((t-s['start'])/.45);v=easing((t-s['start']-.4)/.55)
        text(im,'Relation documentée',(35,166,415,40),19,16,MUTED,1,False)
        d.rounded_rectangle((45,232,438,335),radius=12,fill=PAPER)
        text(im,s['left'],(56,243,370,78),37,23,INK,2)
        y=335+142*u;d.line((241,335,241,y),fill=GOLD,width=5)
        if u>.95:d.polygon([(229,y-12),(253,y-12),(241,y+2)],fill=GOLD)
        text(im,s['relation'],(55,355,370,85),25,17,GOLD,2)
        layer=Image.new('RGBA',(W,H));ld=ImageDraw.Draw(layer);ld.rounded_rectangle((45,488,438,591),radius=12,fill=PAPER)
        text(layer,s['right'],(56,497,370,80),37,23,INK,2)
        layer.putalpha(layer.getchannel('A').point(lambda a:round(a*v)));im.alpha_composite(layer)
    def frame(self,t,captions=True):
        t=max(0.,min(t,self.duration-.0001));i,s,shot=self.state(t)
        im=Image.new('RGBA',(W,H),INK)
        text(im,'ANECDOTE '+self.story['genre'],(25,109,435,30),18,16,GOLD,1)
        if shot['kind']=='document':self.document(im,t,s)
        else:self.picture(im,t,i,s,shot)
        if captions:
            cap=next((c for c in reversed(s['captions']) if c['start']<=t),s['captions'][0])
            text(im,cap['text'],(39,655,405,85),31,24,WHITE,2)
        return im.convert('RGB')
    def audit(self):
        actions=[]
        for i,s in enumerate(self.timeline):
            shot=self.story['shots'][s['shot']]
            for c in s['captions']:self.frame(min(s['end']-.001,c['start']+.01))
            for fraction in (0.,.25,.5,.9):self.frame(s['start']+fraction*(s['end']-s['start']))
            if shot['kind']=='rotate':
                a=s['action_at'];need(s['end']-a>=.68,'Temps insuffisant pour tourner le dessin')
                before=self.frame(a,False);after=self.frame(a+.66,False)
                need(before.tobytes()!=after.tobytes(),'Transformation pixel absente')
                actions.append({'scene':i,'at':a,'kind':'rotation','region':shot['region']})
        return {'scene_count':len(self.timeline),'actions':actions,'word_nodes':0,'artistic_validated':False,'publication_allowed':False}
