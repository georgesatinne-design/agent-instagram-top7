"""Grammaire visuelle pilotée par événements: archives originales, pas diapositives.
Les zones de lecture sont documentées; les mouvements ne créent aucun fait.
"""
import math
from PIL import Image,ImageDraw,ImageOps
from reel_manual import need
from reel_pilot import font,INK,CREAM,YELLOW
from reel_motion_continuous import text_layout

W,H=1080,1920
PAPER='#F3E9D1'
DARK='#241D1B'
def crop(im,box):
    w,h=im.size
    return im.crop(tuple(round(v*(w if i%2==0 else h)) for i,v in enumerate(box)))
def smooth(u):
    u=max(0.,min(1.,u))
    return u*u*(3-2*u)
def place(im,art,box,angle=0.):
    """Fit original at every rotation angle, no stretching or cutting edges."""
    x,y,w,h=box
    a=math.radians(angle);c,s=abs(math.cos(a)),abs(math.sin(a))
    scale=min(w/(c*art.width+s*art.height),h/(s*art.width+c*art.height))
    tile=art.resize((max(1,round(art.width*scale)),max(1,round(art.height*scale))),Image.Resampling.LANCZOS)
    if abs(angle%360)>.001:
        tile=tile.rotate(angle,Image.Resampling.BICUBIC,expand=True,fillcolor=PAPER)
    # The paper-coloured rotating rectangle is an original excerpt, not a recreated panel.
    im.paste(tile,(round(x+(w-tile.width)/2),round(y+(h-tile.height)/2)))
def label(im,s,y,size=54,*,max_lines=2,color=DARK,width=810,caption=False):
    if not s:return
    d=ImageDraw.Draw(im);f,lines=text_layout(d,s,width,size,40,max_lines)
    boxes=[]
    pad=10 if caption else 0
    for i,line in enumerate(lines):
        xy=(485,y+i*round(f.size*1.12));box=d.textbbox(xy,line,font=f,anchor='mm')
        boxes.append((xy,line,box))
    low=min(b[2][1] for b in boxes);high=max(b[2][3] for b in boxes)
    need(high-low<=980-2*pad,'Bloc de texte trop haut : '+s)
    shift=max(270+pad-low,min(0,1250-pad-high))
    boxes=[((xy[0],xy[1]+shift),line,(b[0],b[1]+shift,b[2],b[3]+shift)) for xy,line,b in boxes]
    need(all(b[0]>=80 and b[2]<=890 and b[1]>=270+pad and b[3]<=1250-pad for _,_,b in boxes),'Texte hors zone: '+s)
    if caption:
        x0=min(b[2][0] for b in boxes)-17;y0=min(b[2][1] for b in boxes)-10
        x1=max(b[2][2] for b in boxes)+17;y1=max(b[2][3] for b in boxes)+10
        d.rounded_rectangle((x0,y0,x1,y1),radius=12,fill=DARK)
    for xy,line,box in boxes:d.text(xy,line,font=f,fill=color,anchor='mm')
def anchor(s,name,default=None):
    return next((e['at'] for e in s.get('events',[]) if e.get('kind')==name),default)
def state(s,t):
    """Only time-dependent states participate in frame cache."""
    film=s['film'];layout=film['layout'];elapsed=t-s['start']
    if layout=='rotation':return (layout,round(smooth((t-s['action_at'])/.66),5),elapsed<1.1)
    if layout=='reading_order':
        at=anchor(s,'reading_order',s['start']+1.5)
        return (layout,round(smooth((t-at)/.48),5))
    return (layout,)

def validate_film(m):
    for s in m['beats']:
        f=s.get('film',{})
        need(f.get('layout') in ('rotation','reading_order','stacked_comparison','payoff'),'Grammaire de film absente')
        need(isinstance(f.get('purpose'),str) and f['purpose'].strip(),'Intention de réalisation absente')
        if f['layout']=='rotation':need(s['motion']=='flip','Rotation sans preuve')
        if f['layout']=='reading_order':
            need(len(f.get('regions',[]))==2 and all(r in m['regions'] for r in f['regions']),'Ordre de lecture absent')
            need(any(e.get('kind')=='reading_order' and e.get('word')==f.get('anchor') for e in s.get('visual_events',[])),'Lecture sans ancre')
        if f['layout']=='stacked_comparison':need(s['motion']=='comparison','Comparaison sans preuve')
    return m

def draw(m,s,t,archive,*,clean=False,preview=False):
    im=Image.new('RGB',(W,H),PAPER);d=ImageDraw.Draw(im)
    art=crop(archive,m['regions'][s['region']]);layout=s['film']['layout']
    if layout=='rotation':
        u=smooth((t-s['action_at'])/.66)
        place(im,art,(25,335,925,720),180*u)
        if t-s['start']<1.1:
            label(im,s['film'].get('cue',''),290,48,max_lines=1)
    elif layout=='reading_order':
        at=anchor(s,'reading_order',s['start']+1.5)
        u=smooth((t-at)/.48)
        # Start with the entire document. Then two rows occupy the useful canvas,
        # in reading order, with a genuine change of scale rather than a new slide.
        if u<.999:
            base=Image.new('RGB',(W,H),PAPER);place(base,art,(30,330,910,700))
            target=Image.new('RGB',(W,H),PAPER)
            for i,r in enumerate(s['film']['regions']):place(target,crop(archive,m['regions'][r]),(40,310+i*380,890,340))
            im=Image.blend(base,target,u)
        else:
            for i,r in enumerate(s['film']['regions']):place(im,crop(archive,m['regions'][r]),(40,310+i*380,890,340))
        if u>.95:
            d=ImageDraw.Draw(im);f=font(43)
            d.text((85,290),'1 → 2 → 3',font=f,fill=DARK)
            d.text((85,670),'4 → 5 → 6',font=f,fill=DARK)
    elif layout=='stacked_comparison':
        place(im,art,(80,330,810,335))
        place(im,art.transpose(Image.Transpose.ROTATE_180),(80,725,810,365))
        label(im,'À L’ENDROIT',300,42,max_lines=1)
        label(im,'À L’ENVERS',698,42,max_lines=1)
    elif layout=='payoff':
        place(im,art.transpose(Image.Transpose.ROTATE_180),(30,310,910,650))
        label(im,s['film']['cue'],1010,56,max_lines=1)
    else:raise ValueError('Technique inconnue')
    # No repeated header, frame, brand or competing narrative title. Caption
    # position is outside the proof rectangle, within the project safe area.
    if not clean:
        caption=next((x['text'] for x in reversed(s.get('captions',[])) if x['start']<=t),'')
        if caption:label(im,caption,1140,58,color='white',caption=True,width=760)
    if s['role']=='hook':
        ImageDraw.Draw(im).text((80,170),'ANECDOTE BD',font=font(40,True),fill=DARK)
    if preview:ImageDraw.Draw(im).text((485,1460),'MAQUETTE MUETTE · NON LIVRABLE',font=font(35),fill=DARK,anchor='mm')
    return im

def validate_delivery(path,shots):
    """No silent or uncaptions-only file may be called a review Reel."""
    from reel_quality import inspect
    need(shots and all(s.get('captions') for s in shots),'Sous-titres absents')
    for s in shots:
        need(' '.join(c['text'] for c in s['captions'])==s['text'],'Sous-titres incomplets')
    return inspect(path,shots[-1]['end'])
