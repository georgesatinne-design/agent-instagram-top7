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
SAFE=(80,270,890,1250)
def text_layout(d,s,maxw,preferred,min_size=40,max_lines=2):
    for size in range(preferred,min_size-1,-2):
        f=p.font(size);lines=[];line=''
        for word in s.split():
            test=(line+' '+word).strip()
            if line and d.textlength(test,font=f)>maxw:lines.append(line);line=word
            else:line=test
        if line:lines.append(line)
        if len(lines)<=max_lines and all(d.textlength(x,font=f)<=maxw for x in lines):return f,lines
    raise ValueError('Texte illisible dans zone sûre : '+s)
def label(im,s,x,y,width=780,size=70,fg=p.INK):
    if not s:return
    d=ImageDraw.Draw(im);x=max(80+width/2,min(890-width/2,x)) if width<=810 else 485
    width=min(width,790);f,lines=text_layout(d,s,width,size,38,2)
    for i,line in enumerate(lines):
        xy=(x,y+i*int(f.size*1.12));box=d.textbbox(xy,line,font=f,anchor='mm')
        if not (80<=box[0] and box[2]<=890 and 270<=box[1] and box[3]<=1250):raise ValueError('Texte hors zone sûre : '+s+' '+str(box))
        d.text(xy,line,font=f,fill=fg,anchor='mm')
def captions(im,s):
    if not s:return
    d=ImageDraw.Draw(im);f,lines=text_layout(d,s,755,58,50,2)
    h=int(f.size*1.16);top=1230-2*h
    d.rounded_rectangle((80,top-12,890,1238),radius=18,fill=p.INK)
    for i,line in enumerate(lines):label(im,line,485,top+h/2+i*h+(2-len(lines))*h/2,750,f.size,p.CREAM)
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

def nameplate(im,name,x,y,maxw=340):
    d=ImageDraw.Draw(im);f,lines=text_layout(d,name,maxw-30,44,32,1)
    x=max(80+maxw/2,min(890-maxw/2,x))
    w=d.textlength(name,font=f)+30
    d.rounded_rectangle((x-w/2,y-31,x+w/2,y+31),radius=10,fill=p.INK)
    label(im,name,x,y,maxw-8,f.size,p.CREAM)

def draw(s,sec,images,meta,hook,stage_start):
    role=s['role'];template=s['template'];ids=s['assets'];local=sec-s['start']
    e=event(s,sec);mode=e['mode'] if e else 'base'
    bg=p.INK if role=='hook' else p.YELLOW if role=='payoff' else p.CREAM
    im=Image.new('RGBA',(p.W,p.H),bg);d=ImageDraw.Draw(im)
    # Fixed world geometry: large ink-on-paper compositions, not a moving background.
    if role=='hook':
        d.polygon(((0,575),(1080,575),(1080,1420),(0,1730)),fill=p.YELLOW)
        label(im,hook['subject'].upper(),485,372,790,106,p.YELLOW)
        
        label(im,hook['benefit'].upper(),485,465,790,65,p.CREAM)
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
        fixed_archive(im,art,(0,455,1080,530),detail)
        d.rounded_rectangle((40,320,1040,450),radius=17,fill=p.INK)
        label(im,e.get('headline',s.get('headline','')) if e else s.get('headline',''),485,365,790,57,p.YELLOW)
        d.rounded_rectangle((80,995,890,1050),radius=14,fill=p.INK)
        label(im,e.get('detail',s.get('detail','')) if e else s.get('detail',''),485,1022,780,40,p.CREAM)
    elif role!='hook':
        headline=e.get('headline',s.get('headline','')) if e else s.get('headline','')
        if headline:
            # One brief directional entrance of the keyword, then perfectly stationary.
            dx,_=entry(sec-e['at'],0,0) if e else (0,0)
            label(im,headline,485+dx,365,790,65)
    coords={}
    if template=='hero':
        aid=ids[0];art=images[aid]
        if role=='hook':
            # All the essential information is present at frame zero.
            fit(im,art,355,850,650,505)
        else:fit(im,art,485,790,950,600)
        coords[meta[aid]['subjects'][0]]=(355,850)
    elif template=='pair':
        # Staggered panel composition exploits the vertical frame instead of two tiny cards.
        slots=[(255,690,510,400),(755,805,540,345)]
        actor=s.get('actor');target=s.get('target')
        # A cut to a single existing character is permitted only at an explicit word event.
        focus=e.get('subject') if e and mode=='focus' else None
        for i,(aid,(x,y,mw,mh)) in enumerate(zip(ids,slots)):
            subject=meta[aid]['subjects'][0]
            if focus and focus!=subject:continue
            if focus:
                x,y,mw,mh=485,740,960,500
            if role=='introduction' and i==1 and sec<s.get('action_at',0):continue
            offset=(0,0)
            if role=='introduction' and i==1:
                offset=entry(sec-s.get('action_at',s['start']),180,0,.24)
            if role=='twist' and s['transition']=='cut' and subject==actor:
                offset=entry(local,180,0,.24)
            fit(im,images[aid],x,y,mw,mh,offset)
            coords[subject]=(x,y)
            nameplate(im,meta[aid]['name'].upper(),x,1015 if focus else (925 if i==0 else 1015))
    elif template=='relationship':
        slots=[(485,565,415,220),(235,850,390,215),(745,850,390,215)]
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
            nameplate(im,meta[aid]['name'].upper(),x,y+mh/2+36,300)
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
                p.brick_symbol(im,730+85*(1-q),715,1.15)
            else:
                # The last reveal occupies its own unobstructed strip.
                p.brick_symbol(im,485,790,0.92)
    if role=='hook' and event(s,sec,'heart'):
        heart(d,730,910,38)
    if role=='reveal' and mode=='focus':
        heart(d,795,555,35)
    d=ImageDraw.Draw(im);d.rounded_rectangle((80,270,890,327),radius=12,fill=p.INK)
    label(im,hook['format'],325,299,470,44,p.YELLOW)
    d.text((865,299),'Illyadera',font=p.font(35,True),fill=p.CREAM,anchor='rm')
    cap=next((c['text'] for c in reversed(s['captions']) if c['start']<=sec),'')
    if cap:captions(im,cap)
    return im.convert('RGB')

def cover(s,images,meta,hook,title):
    # Cover is composed separately: shorter profile-grid-safe title, no captions.
    from copy import deepcopy
    frame=deepcopy(s);frame['captions']=[]
    h={**hook,'benefit':title}
    return draw(frame,0,images,meta,h,0)
