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

def draw(s,sec,images,meta,hook,stage_start):
    role=s['role'];template=s['template'];ids=s['assets'];t=sec-stage_start
    im=Image.new('RGBA',(p.W,p.H),p.CREAM);d=ImageDraw.Draw(im)
    # Diagonals move behind the foreground, not over the reading area.
    shift=32*math.sin(t*1.5)
    d.polygon(((0,0),(1080,0),(1080,560+shift),(0,690+shift)),fill=p.YELLOW)
    d.polygon(((0,1260-shift),(1080,1120-shift),(1080,1920),(0,1920)),fill='#F1DFC0')
    if role=='hook':
        # First frame already answers what, why, and format. No logo-only opening.
        d.rectangle((0,0,1080,395),fill=p.INK)
        label(im,hook['subject'].upper(),540,232,940,116,p.YELLOW)
        label(im,hook['category'],540,335,900,50,p.CREAM)
        label(im,hook['benefit'].upper(),540,440,920,77)
    else:
        label(im,s.get('headline',''),540,270,920,77)
    if template=='archive':
        art=images[ids[0]]
        # Contain the whole archive, then travel across an enlarged version.
        tile=ImageOps.contain(art,(960,880),Image.Resampling.LANCZOS)
        p.photo(im,tile,(55,460,970,790),(.5+.045*math.sin(t),.5),1.03+.075*p.smooth(t/2.5))
        d.rounded_rectangle((60,1210,1020,1310),radius=15,fill=p.INK)
        label(im,s.get('detail',''),540,1255,900,43,p.CREAM)
    slots=[]
    if template=='hero':slots=[(540,920 if role=='hook' else 830,870,510)]
    elif template=='pair':slots=[(295,825,470,535),(785,825,470,535)]
    elif template=='relationship':
        slots=[(540,610,440,300),(285,1040,420,300),(795,1040,420,300)]
        for a,b in ((0,1),(1,2),(2,0)):d.line((slots[a][0],slots[a][1],slots[b][0],slots[b][1]),fill=p.INK,width=8)
    coords={}
    for i,(aid,(x,y,maxw,maxh)) in enumerate(zip(ids,slots)):
        art=images[aid]
        if template=='pair' and role=='introduction' and i==1 and sec<s.get('action_at',0):continue
        phase=(sum(ord(c) for c in aid)%37)/8
        dx,dy,z=pose(t,phase,.7 if template=='relationship' else 1)
        if role=='action' and meta[aid]['subjects']==[s.get('actor')] and sec>=s.get('action_at',1e9):
            u=p.smooth((sec-s['action_at'])/.45);dx+=(-1 if i else 1)*55*math.sin(math.pi*u)
        if role=='reveal' and meta[aid]['subjects']==[s.get('actor')]:
            z+=.07*p.smooth((sec-s['start'])/.4)
        width=min(maxw,maxh*art.width/art.height)*z
        composite(im,art,x+dx,y+dy,width)
        # Stable text, no vibration. Labels inside a distinct safe region.
        label(im,meta[aid]['name'].upper(),x,y+maxh/2+45,400,40)
        for sub in meta[aid]['subjects']:coords[sub]=(x+dx,y+dy)
    action=s.get('action_at')
    if action is not None and sec>=action:
        u=p.smooth((sec-action)/.6);sym=s.get('symbol');a=coords.get(s.get('actor'));b=coords.get(s.get('target'))
        if sym=='throw' and a and b:
            x=a[0]+(b[0]-a[0])*u;y=600-150*math.sin(math.pi*u)
            p.brick_symbol(im,x,y,.95)
        elif sym=='arrow' and a and b:arrow(d,(a[0],550),(b[0],550),u,p.INK)
        elif sym=='heart' and a and b:
            arrow(d,(a[0],550),(b[0],550),u,'#A62E58');heart(d,540,590,34+5*math.sin(5*t))
        elif sym=='brick':
            # Final object above the subtitles, separate from the character labels.
            p.brick_symbol(im,540,710 if role=='hook' else 850,1.05+.12*math.sin(math.pi*u))
    # Brand format from first frame onward; does not displace the subject.
    d.rounded_rectangle((50,85,1030,162),radius=16,fill=p.INK)
    # Format lisible dès image zéro, stable durant la vidéo, sans écran d'intro.
    d.text((70,123),hook['format'],font=p.font(48),fill=p.YELLOW,anchor='lm')
    d.text((1000,123),'Illyadera',font=p.font(38,True),fill=p.CREAM,anchor='rm')
    cap=next((c['text'] for c in reversed(s['captions']) if c['start']<=sec),'')
    if cap:p.subtitle(im,cap)
    return im.convert('RGB')
