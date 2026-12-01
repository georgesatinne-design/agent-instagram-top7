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

def pose(t,phase=0,amplitude=1):
    """Translation et échelle fractionnaires; pas d'aléatoire image par image."""
    return (amplitude*23*math.sin(1.7*t+phase),amplitude*14*math.sin(2.1*t+phase),1+amplitude*.055*math.sin(1.25*t+phase))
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

def camera(t,period=1.55):
    """Accent de caméra continu, non périodique à l'échelle d'un plan."""
    phase=t/period
    u=phase-math.floor(phase)
    # Deux amplitudes successives, avec raccord à la même pose aux bornes.
    return math.sin(math.pi*u)**2

def draw(s,sec,images,meta,hook,stage_start):
    role=s['role'];template=s['template'];ids=s['assets'];t=sec-stage_start
    local=sec-s['start'];u=p.smooth(local/max(.1,s['end']-s['start']))
    accent=camera(t)
    bg=p.INK if role in ('hook','conflict') else p.YELLOW if role in ('reveal','payoff') else p.CREAM
    fg=p.CREAM if bg==p.INK else p.INK
    im=Image.new('RGBA',(p.W,p.H),bg);d=ImageDraw.Draw(im)
    # Composition pleine hauteur: aplats hors cadre, diagonales en mouvement.
    shift=100*math.sin(1.35*t)
    contrast=p.YELLOW if bg==p.INK else p.CREAM if bg==p.YELLOW else '#E9D1A8'
    d.polygon(((0,500+shift),(1080,180+shift),(1080,1420+shift),(0,1730+shift)),fill=contrast)
    d.polygon(((0,1460-shift),(1080,1190-shift),(1080,1920),(0,1920)),fill=p.INK)
    if role=='hook':
        # Format, titre et promesse entièrement visibles à l'image zéro.
        d.rectangle((0,0,1080,535),fill=p.INK)
        label(im,hook['subject'].upper(),540,250,940,116,p.YELLOW)
        label(im,hook['category'],540,350,900,46,p.CREAM)
        label(im,hook['benefit'].upper(),540,420,940,67,p.CREAM)
    if template=='archive':
        art=images[ids[0]]
        # Grand plan documentaire suivi d'un recadrage franc sur la même archive.
        cut=local>=1.35
        z=1.03+.16*p.smooth(local/1.35) if not cut else 1.34+.16*p.smooth((local-1.35)/1.8)
        p.photo(im,art,(0,185,1080,1150),(.46+.09*u,.48+.045*u),z)
        d.rounded_rectangle((40,200,1040,360),radius=18,fill=p.INK)
        label(im,s.get('headline',''),540,260,940,64,p.YELLOW)
        d.rounded_rectangle((45,1210,1035,1320),radius=15,fill=p.INK)
        label(im,s.get('detail',''),540,1255,920,43,p.CREAM)
    elif role!='hook':
        d.rounded_rectangle((40,205,1040,390),radius=18,fill=bg)
        label(im,s.get('headline',''),540,275,960,78,fg)
    slots=[]
    if template=='hero':slots=[(540,950 if role=='hook' else 850,1110,820)]
    elif template=='pair':
        # Same two characters keep their side; asymmetrical focus travels with the actor.
        slots=[(245,825,620,740),(825,825,620,740)]
    elif template=='relationship':
        slots=[(540,625,550,365),(245,1080,520,380),(835,1080,520,380)]
        for a,b in ((0,1),(1,2),(2,0)):d.line((slots[a][0],slots[a][1],slots[b][0],slots[b][1]),fill=p.INK,width=12)
    coords={}
    for i,(aid,(x,y,maxw,maxh)) in enumerate(zip(ids,slots)):
        art=images[aid]
        if template=='pair' and role=='introduction' and i==1 and sec<s.get('action_at',0):continue
        phase=(sum(ord(c) for c in aid)%37)/8
        # Wide travel and zoom, eased from a single source. No 1px stepping.
        dx=55*math.sin(.9*t+phase);dy=37*math.sin(1.15*t+phase)
        z=1+.095*math.sin(.9*t+phase)+.10*accent
        if role=='hook':
            # Immediate graphic punch, not an empty logo animation.
            enter=1-p.smooth(local/.28)
            z+=.20*enter;dx+=85*enter
        if template=='pair':
            actor=meta[aid]['subjects']==[s.get('actor')]
            focus=p.smooth(local/.35)
            z+=.18*focus if actor else -.10*focus
            dx+=(-1 if i==0 else 1)*25*focus
            if role=='action' and actor and sec>=s.get('action_at',1e9):
                q=p.smooth((sec-s['action_at'])/.45);dx+=(-1 if i else 1)*105*math.sin(math.pi*q)
        width=min(maxw,maxh*art.width/art.height)*z
        composite(im,art,x+dx,y+dy,width)
        # Keep names readable and independent of motion. Only once per character slot.
        name=meta[aid]['name'].upper();ny=1265 if template!='relationship' else (850 if i==0 else 1290)
        nx=min(850,max(210,x));d=ImageDraw.Draw(im)
        d.rounded_rectangle((nx-190,ny-34,nx+190,ny+34),radius=13,fill=p.INK)
        label(im,name,nx,ny,350,42,p.CREAM)
        for sub in meta[aid]['subjects']:coords[sub]=(x+dx,y+dy)
    action=s.get('action_at')
    if action is not None and sec>=action:
        q=p.smooth((sec-action)/.48);sym=s.get('symbol');a=coords.get(s.get('actor'));b=coords.get(s.get('target'))
        if sym=='throw' and a and b:
            x=a[0]+(b[0]-a[0])*q;y=600-205*math.sin(math.pi*q)
            p.brick_symbol(im,x,y,1.05+.24*math.sin(math.pi*q))
        elif sym=='arrow' and a and b:arrow(d,(a[0],550),(b[0],550),q,p.INK)
        elif sym=='heart' and a and b:
            arrow(d,(a[0],530),(b[0],530),q,'#A62E58');heart(d,540,555,40+8*math.sin(5*t))
        elif sym=='brick':
            # The object arrives on the spoken word, never a separate slideshow card.
            p.brick_symbol(im,540+170*(1-q),760 if role=='hook' else 850,1.25+.25*math.sin(math.pi*q))
    d=ImageDraw.Draw(im)
    d.rounded_rectangle((50,85,1030,162),radius=16,fill=p.INK)
    d.text((70,123),hook['format'],font=p.font(48),fill=p.YELLOW,anchor='lm')
    d.text((1000,123),'Illyadera',font=p.font(38,True),fill=p.CREAM,anchor='rm')
    cap=next((c['text'] for c in reversed(s['captions']) if c['start']<=sec),'')
    if cap:p.subtitle(im,cap)
    return im.convert('RGB')
