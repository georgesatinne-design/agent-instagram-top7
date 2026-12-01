"""Moteur motion comic: composition et mouvement indépendants de la narration.
Le mouvement est échantillonné à 30 fps, depuis les originaux, jamais une
image précédente. Les positions restent stables aux raccords de composition.
"""
import math
from PIL import Image,ImageDraw,ImageOps
import reel_pilot as p
from reel_sync_story import tokens

def format_label(category):
    words=tokens(category)
    if 'manga' in words:return 'ANECDOTE MANGA'
    if 'comics' in words:return 'ANECDOTE COMICS'
    if 'bd' in words or 'bande dessinee' in ' '.join(words):return 'ANECDOTE BD'
    raise ValueError('Univers éditorial non identifié')

def validate_hook(manifest):
    h=manifest['hook'];first=manifest['beats'][0]
    for k in ('subject','category','benefit','format','spoken_prefix','proof'):
        if not isinstance(h.get(k),str) or not h[k].strip():raise ValueError('Accroche sans '+k)
    if first['role']!='hook' or not h.get('image_subjects') or not set(h['image_subjects'])<=set(first['subjects']):raise ValueError('Sujet visuel de l’accroche absent')
    prefix=tokens(h['spoken_prefix'])
    if not prefix or tokens(first['text'])[:len(prefix)]!=prefix:raise ValueError('La voix ne commence pas par le sujet')
    if len(h['subject'].split())>8 or len(h['benefit'].split())>10 or len(h['category'].split())>5:raise ValueError('Accroche illisible en un regard')
    if h['format']!=format_label(h['category']):raise ValueError('Le format anecdote et son univers doivent être explicites')
    if not h['proof'].startswith('https://'):raise ValueError('Accroche non documentée')
    return h

def composite(im,art,x,y,width):
    # ROI locale: une seule interpolation bicubique, mouvement subpixel préservé.
    scale=width/art.width;height=art.height*scale
    left=math.floor(x-width/2)-3;top=math.floor(y-height/2)-3
    w=math.ceil(width)+8;h=math.ceil(height)+8
    tile=art.transform((w,h),Image.Transform.AFFINE,(1/scale,0,art.width/2-(x-left)/scale,0,1/scale,art.height/2-(y-top)/scale),resample=Image.Resampling.BICUBIC)
    im.alpha_composite(tile,(left,top))
def label(im,s,x,y,width=900,size=70,fg=p.INK):
    if not s:return
    d=ImageDraw.Draw(im);f,lines=p.words(d,s,width,size)
    # Reserve actual measured bounds rather than guessed line widths.
    for i,line in enumerate(lines):d.text((x,y+i*int(f.size*1.12)),line,font=f,fill=fg,anchor='mm')
def arrow(d,a,b,u,color):
    x,y=a;xx,yy=b;ex=x+(xx-x)*u;ey=y+(yy-y)*u
    d.line((x,y,ex,ey),fill=color,width=12)
    if u>.95:
        dx=xx-x;dy=yy-y;z=max(1,math.hypot(dx,dy));dx/=z;dy/=z
        d.polygon(((xx,yy),(xx-40*dx+25*dy,yy-40*dy-25*dx),(xx-40*dx-25*dy,yy-40*dy+25*dx)),fill=color)
def heart(d,x,y,r):
    col='#A62E58'
    d.ellipse((x-2*r,y-r,x,y+r),fill=col);d.ellipse((x,y-r,x+2*r,y+r),fill=col)
    d.polygon(((x-1.94*r,y+.45*r),(x+1.94*r,y+.45*r),(x,y+2.6*r)),fill=col)

def ease(t,d=.28):
    """One finite, monotone ease. No loop, overshoot, oscillation or return."""
    return p.smooth(t/d)

def entry(t,dx=0,dy=0,d=.28):
    a=1-ease(t,d)
    return dx*a,dy*a

def event(s,sec,mode=None):
    return next((e for e in reversed(s.get('events',[])) if e['at']<=sec and (mode is None or e['mode']==mode)),None)

def fixed_archive(im,art,box,focus=None):
    """Cut to a documented crop. No camera movement during reading."""
    if focus:
        art=p.crop(art,focus)
    x,y,w,h=box
    tile=ImageOps.contain(art,(w,h),Image.Resampling.LANCZOS)
    im.paste(tile,(x+(w-tile.width)//2,y+(h-tile.height)//2))

def fit(im,art,x,y,maxw,maxh,offset=(0,0)):
    w=min(maxw,maxh*art.width/art.height)
    composite(im,art,x+offset[0],y+offset[1],w)

def nameplate(im,name,x,y,maxw=420):
    d=ImageDraw.Draw(im);f=p.font(42)
    if d.textlength(name,font=f)>maxw-28:f=p.font(34)
    w=min(maxw,d.textlength(name,font=f)+46)
    d.rounded_rectangle((x-w/2,y-36,x+w/2,y+36),radius=12,fill=p.INK)
    d.text((x,y),name,font=f,fill=p.CREAM,anchor='mm')

def draw(s,sec,images,meta,hook,stage_start):
    role=s['role'];template=s['template'];ids=s['assets'];local=sec-s['start']
    e=event(s,sec);mode=e['mode'] if e else 'base'
    bg=p.INK if role=='hook' else p.YELLOW if role=='payoff' else p.CREAM
    im=Image.new('RGBA',(p.W,p.H),bg);d=ImageDraw.Draw(im)
    # Fixed world geometry: large ink-on-paper compositions, not a moving background.
    if role=='hook':
        d.polygon(((0,535),(1080,535),(1080,1420),(0,1730)),fill=p.YELLOW)
        label(im,hook['subject'].upper(),540,250,940,116,p.YELLOW)
        label(im,hook['category'],540,350,900,46,p.CREAM)
        label(im,hook['benefit'].upper(),540,420,940,67,p.CREAM)
    elif template=='archive':
        d.rectangle((0,185,1080,1330),fill=p.INK)
    elif template=='pair':
        d.polygon(((0,360),(1080,185),(1080,980),(0,1200)),fill=p.YELLOW)
        d.polygon(((0,1200),(1080,980),(1080,1920),(0,1920)),fill='#E9D1A8')
    else:
        d.polygon(((0,1350),(1080,1170),(1080,1920),(0,1920)),fill=p.INK)
    if template=='archive':
        art=images[ids[0]]
        # Establishing shot, then an explicitly annotated detail of this same archive.
        detail=e.get('crop') if e and mode=='archive_detail' else None
        fixed_archive(im,art,(25,370,1030,820),detail)
        d.rounded_rectangle((36,200,1044,355),radius=17,fill=p.INK)
        label(im,e.get('headline',s.get('headline','')) if e else s.get('headline',''),540,260,960,62,p.YELLOW)
        d.rounded_rectangle((38,1200,1042,1310),radius=14,fill=p.INK)
        label(im,e.get('detail',s.get('detail','')) if e else s.get('detail',''),540,1250,940,43,p.CREAM)
    elif role!='hook':
        headline=e.get('headline',s.get('headline','')) if e else s.get('headline','')
        if headline:
            # One brief directional entrance of the keyword, then perfectly stationary.
            dx,_=entry(sec-e['at'],0,0) if e else (0,0)
            label(im,headline,540+dx,260,940,70)
    coords={}
    if template=='hero':
        aid=ids[0];art=images[aid]
        if role=='hook':
            # All the essential information is present at frame zero.
            fit(im,art,475,940,930,650)
        else:fit(im,art,540,850,1020,840)
        coords[meta[aid]['subjects'][0]]=(475,940)
    elif template=='pair':
        # Staggered panel composition exploits the vertical frame instead of two tiny cards.
        slots=[(280,690,540,540),(775,1050,540,500)]
        actor=s.get('actor');target=s.get('target')
        # A cut to a single existing character is permitted only at an explicit word event.
        focus=e.get('subject') if e and mode=='focus' else None
        for i,(aid,(x,y,mw,mh)) in enumerate(zip(ids,slots)):
            subject=meta[aid]['subjects'][0]
            if focus and focus!=subject:continue
            if focus:
                x,y,mw,mh=540,850,970,820
            if role=='introduction' and i==1 and sec<s.get('action_at',0):continue
            offset=(0,0)
            if role=='introduction' and i==1:
                offset=entry(sec-s.get('action_at',s['start']),180,0,.24)
            if role=='twist' and s['transition']=='cut' and subject==actor:
                offset=entry(local,180,0,.24)
            fit(im,images[aid],x,y,mw,mh,offset)
            coords[subject]=(x,y)
            nameplate(im,meta[aid]['name'].upper(),x,1255 if focus else (410 if i==0 else 1280))
    elif template=='relationship':
        slots=[(540,600,480,335),(255,1060,460,345),(825,1060,460,345)]
        subjects=[meta[aid]['subjects'][0] for aid in ids]
        # Draw edges only when the corresponding relation is narrated.
        for ev in s.get('events',[]):
            if ev['mode']!='edge' or sec<ev['at']:continue
            if ev['actor'] not in subjects or ev['target'] not in subjects:continue
            ai=subjects.index(ev['actor']);bi=subjects.index(ev['target'])
            x,y=slots[ai][:2];xx,yy=slots[bi][:2]
            arrow(d,(x,y),(xx,yy),ease(sec-ev['at'],.35),'#A62E58')
        for aid,(x,y,mw,mh) in zip(ids,slots):
            fit(im,images[aid],x,y,mw,mh)
            coords[meta[aid]['subjects'][0]]=(x,y)
            nameplate(im,meta[aid]['name'].upper(),x,y+mh/2+45,360)
    # Object animation is an editorial action, not an oscillating camera.
    action=s.get('action_at')
    if action is not None and sec>=action:
        q=ease(sec-action,.35);sym=s.get('symbol');a=coords.get(s.get('actor'));b=coords.get(s.get('target'))
        if sym=='throw' and a and b:
            x=a[0]+(b[0]-a[0])*q;y=a[1]+(b[1]-a[1])*q-180*math.sin(math.pi*q)
            # Pictogram only; no fabricated panel or facial animation.
            if q<1:p.brick_symbol(im,x,y,1.05)
            else:
                p.brick_symbol(im,b[0],b[1]-155,.95)
        elif sym=='arrow' and a and b:
            arrow(d,(a[0],a[1]+90),(b[0],b[1]-90),q,p.INK)
        elif sym=='heart' and a and b:
            # Reveal once, then settle. Heart appears in the gap between the figures.
            heart(d,540,850,40*max(.1,q))
        elif sym=='brick':
            if role=='hook':
                p.brick_symbol(im,790+150*(1-q),760,1.25)
            else:
                # The last reveal occupies its own unobstructed strip.
                p.brick_symbol(im,540,840,1.2)
    if role=='hook' and event(s,sec,'heart'):
        heart(d,810,925,42)
    if role=='reveal' and mode=='focus':
        heart(d,815,570,45)
    d=ImageDraw.Draw(im);d.rounded_rectangle((50,85,1030,162),radius=16,fill=p.INK)
    d.text((70,123),hook['format'],font=p.font(48),fill=p.YELLOW,anchor='lm')
    d.text((1000,123),'Illyadera',font=p.font(38,True),fill=p.CREAM,anchor='rm')
    cap=next((c['text'] for c in reversed(s['captions']) if c['start']<=sec),'')
    if cap:p.subtitle(im,cap)
    return im.convert('RGB')
