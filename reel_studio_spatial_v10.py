"""V10 spatial realization on top of the approved V9, not a new slideshow.
No publishing code. A semantic object survives every state transition.
The camera fits the whole evolving composition within a safe reading area.
"""
import math
from PIL import Image,ImageDraw,ImageOps,ImageFilter
from reel_studio_continuity_v9 import Director,W,H,P,smooth,mix,draw_text,need
SAFE=(28,96,490,628)

def fit_camera(boxes,safe=SAFE):
    if not boxes:return (1.,0.,0.)
    x0=min(b[0] for b in boxes);y0=min(b[1] for b in boxes)
    x1=max(b[0]+b[2] for b in boxes);y1=max(b[1]+b[3] for b in boxes)
    x,y,r,b=safe
    s=min(1.24,(r-x)/max(1,x1-x0),(b-y)/max(1,y1-y0))
    return s,(x+r-s*(x0+x1))/2,(y+b-s*(y0+y1))/2

def transform(box,camera):
    s,x,y=camera
    return (box[0]*s+x,box[1]*s+y,box[2]*s,box[3]*s)

def inside(box,safe=SAFE,tolerance=1):
    x,y,w,h=box;l,t,r,b=safe
    return x>=l-tolerance and y>=t-tolerance and x+w<=r+tolerance and y+h<=b+tolerance

def coverage(boxes,safe=SAFE):
    x,y,r,b=safe;mask=Image.new('1',(r-x,b-y));d=ImageDraw.Draw(mask)
    for X,Y,w,h in boxes:d.rectangle((round(X-x),round(Y-y),round(X+w-x),round(Y+h-y)),fill=1)
    return sum(mask.getdata())/((r-x)*(b-y))

class SpatialDirector(Director):
    def __init__(self,*args):
        super().__init__(*args)
        self.duration=self.timeline['beats'][-1]['end'];self.cameras=[]
        for beat in self.timeline['beats']:
            boxes=[]
            for i in range(13):
                t=beat['start']+(beat['end']-beat['start'])*i/13
                boxes.extend(l['box'] for l in super().state(t).values() if l.get('alpha',0)>.05 and 'box' in l)
            self.cameras.append(fit_camera(boxes))
        root=self.score['persistent']
        a=self.assets[self.tracks[root][0][3]['asset']]
        bg=ImageOps.fit(a,(W,H)).filter(ImageFilter.GaussianBlur(10))
        self.background=Image.blend(self.background,bg,.105)
    def camera(self,t):
        i=max(i for i,b in enumerate(self.timeline['beats']) if b['start']<=t)
        b=self.timeline['beats'][i];c=self.cameras[i]
        if i and t-b['start']<.7:c=mix(self.cameras[i-1],c,smooth((t-b['start'])/.7))
        boxes=[l['box'] for l in super().state(t).values() if l.get('alpha',0)>.05 and 'box' in l]
        if not all(inside(transform(b,c)) for b in boxes):c=fit_camera(boxes)
        return c
    def state(self,t):
        c=self.camera(t);out=super().state(t)
        for l in out.values():
            if 'box' in l:l['box']=transform(l['box'],c)
            if l['kind']=='label':l['size']=max(14,round(l.get('size',32)*c[0]))
        return out
    def frame(self,t,captions=True):
        im=super().frame(t,False)
        if captions:
            b=next(b for b in reversed(self.timeline['beats']) if b['start']<=t)
            c=next((x for x in reversed(b['captions']) if x['start']<=t),b['captions'][0]);d=ImageDraw.Draw(im)
            d.rounded_rectangle((29,638,488,708),radius=10,fill=P['ink'])
            draw_text(d,c['text'],(36,642,445,62),25,P['white'])
        return im
    def spatial_audit(self):
        before=[];after=[];bad=0
        for j in range(math.ceil(self.duration*5)):
            t=j/5
            old=[l['box'] for l in super().state(t).values() if l.get('alpha',0)>.5 and 'box' in l]
            new=[l['box'] for l in self.state(t).values() if l.get('alpha',0)>.5 and 'box' in l]
            before.append(coverage(old));after.append(coverage(new))
            bad+=sum(not inside(b) for b in new)
        return {'mean_box_coverage_baseline':sum(before)/len(before),'mean_box_coverage_candidate':sum(after)/len(after),'out_of_safe_area':bad,'samples':len(before),'metric':'Layer boxes, not aesthetic quality'}

def interpolate(a,b,u):
    if isinstance(a,bool) or isinstance(b,bool):return b if u>=1 else a
    if isinstance(a,(int,float)) and isinstance(b,(int,float)):return a+(b-a)*u
    if isinstance(a,(tuple,list)) and isinstance(b,(tuple,list)):
        need(len(a)==len(b),'Dimension changed')
        return mix(a,b,u)
    return b if u>=1 else a

class MotionTrack:
    """Independent property animation; no reset at speech-unit boundaries."""
    def __init__(self,initial):
        self.initial=dict(initial);self.keys=[]
    def change(self,t,duration,**fields):
        need(t>=0 and duration>=0 and (not self.keys or t>=self.keys[-1][1]-1e-6),'Overlapping keyframes')
        old=self.at(t);new={**old,**fields}
        self.keys.append((t,t+duration,old,new));return self
    def at(self,t):
        r=dict(self.initial)
        for a,b,old,new in self.keys:
            if t<a:break
            if t>=b:r=dict(new);continue
            u=smooth((t-a)/(b-a))
            r={k:interpolate(old.get(k,v),v,u) for k,v in new.items()};break
        return r

def proof_tile(image,crop,width,height,angle=0):
    """Lossless geometry of the source within the target box; no invented pixels.
    Rotation must be explicitly permitted by the documentary dossier.
    """
    a,b,c,d=crop
    need(0<=a<c<=1 and 0<=b<d<=1 and width>0 and height>0,'Invalid proof crop')
    im=image.crop((round(a*image.width),round(b*image.height),round(c*image.width),round(d*image.height)))
    theta=math.radians(angle%180);iw,ih=im.size
    rw=abs(iw*math.cos(theta))+abs(ih*math.sin(theta));rh=abs(iw*math.sin(theta))+abs(ih*math.cos(theta))
    s=min(width/max(1,rw),height/max(1,rh))
    im=im.resize((max(1,math.floor(iw*s)),max(1,math.floor(ih*s))),Image.Resampling.LANCZOS)
    return im.convert('RGBA').rotate(-angle,resample=Image.Resampling.BICUBIC,expand=True)

def validate_continuity(tracks,root,duration):
    need(root in tracks and duration>0,'Missing persistent proof')
    for j in range(math.ceil(duration*10)):
        t=j/10
        need(tracks[root].at(t).get('alpha',1)>=.99,'Persistent evidence hidden')
        for tr in tracks.values():
            x=tr.at(t)
            need(0<=x.get('alpha',1)<=1,'Opacity')
            if x.get('alpha',1)>.01 and 'box' in x:need(inside(x['box']), 'Element leaves reading area')
    return {'persistent_proof':True,'samples':math.ceil(duration*10),'artistic_validated':False,'publication_allowed':False}

def choose_spatial_layout(aspects,weights,prior=None,safe=SAFE):
    """Rank arrangements for one to three evidence objects using their intrinsic
    aspect ratios, information priority and displacement from the previous
    composition. Returns boxes, not new scenes or titles.
    """
    n=len(aspects);need(1<=n<=3 and len(weights)==n and all(a>0 for a in aspects) and all(w>0 for w in weights),'Invalid visual objects')
    x,y,r,b=safe;w=r-x;h=b-y;g=12;candidates=[]
    if n==1:candidates=[[(x,y,w,h)]]
    else:
        candidates.append([(x+i*(w+g)/n,y,(w-(n-1)*g)/n,h) for i in range(n)])
        candidates.append([(x,y+i*(h+g)/n,w,(h-(n-1)*g)/n) for i in range(n)])
        if n==3:
            candidates.append([(x,y,w,h*.57),(x,y+h*.57+g,(w-g)/2,h*.43-g),(x+(w+g)/2,y+h*.57+g,(w-g)/2,h*.43-g)])
    def score(boxes):
        area=0.;move=0.
        for i,(X,Y,W0,H0) in enumerate(boxes):
            iw=min(W0,H0*aspects[i]);ih=iw/aspects[i]
            area+=weights[i]*iw*ih/(w*h)
            if prior and i<len(prior):
                px,py,pw,ph=prior[i];move+=math.hypot(X+W0/2-px-pw/2,Y+H0/2-py-ph/2)/math.hypot(w,h)
        return area-.12*move
    boxes=max(candidates,key=score)
    need(all(inside(b,safe) for b in boxes),'Invalid layout')
    return boxes
