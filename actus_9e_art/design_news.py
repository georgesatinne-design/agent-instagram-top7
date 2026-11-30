"""DA NEWS Illyadera : composition déterministe et médias locaux approuvés."""
from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps

VERSION='ACTUS_NEWS_V5'
BG='#30143F'
YELLOW='#FFDE32'
CREAM='#FFF8EE'
MUTED='#826E8D'
W,H=1080,1350

@lru_cache(maxsize=128)
def face(size,kind='regular'):
    paths={
      'regular':['/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'],
      'bold':['/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'],
      'headline':['/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-BoldOblique.ttf','/usr/share/fonts/truetype/liberation2/LiberationSans-BoldItalic.ttf'],
      'script':['/usr/share/fonts/truetype/dejavu/DejaVuSerif-Italic.ttf'],
      'mono':['/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf']}
    for p in paths[kind]:
        if Path(p).is_file():return ImageFont.truetype(p,size)
    return ImageFont.load_default()

def fit(d,text,box,*,size=40,minimum=26,kind='regular',color=CREAM,leading=1.15):
    x,y,w,h=box
    for n in range(size,minimum-1,-1):
        f=face(n,kind);lines=[];line=''
        for word in str(text).split():
            trial=(line+' '+word).strip()
            if d.textlength(trial,font=f)<=w:line=trial
            else:
                if line:lines.append(line)
                line=word
        if line:lines.append(line)
        step=round(n*leading)
        if lines and step*len(lines)<=h and all(d.textlength(s,font=f)<=w for s in lines):
            for i,s in enumerate(lines):d.text((x,y+i*step),s,font=f,fill=color,anchor='lt')
            return
    raise ValueError('Texte ACTUS hors gabarit : '+str(text)[:65])

def mark(im,photo=None,label='9e ART'):
    d=ImageDraw.Draw(im)
    # Courbe descendante du 9, indépendante du visuel et du texte.
    pts=[]
    a,b,c,e=(536,670),(523,1038),(225,1090),(-70,1200)
    for i in range(101):
        t=i/100;q=1-t
        pts.append(tuple(round(q**3*a[j]+3*q*q*t*b[j]+3*q*t*t*c[j]+t**3*e[j]) for j in (0,1)))
    d.line(pts,fill=YELLOW,width=61,joint='curve')
    d.ellipse((40,449,574,920),fill=YELLOW)
    x,y,w,h=72,480,470,410
    mask=Image.new('L',(w,h));ImageDraw.Draw(mask).ellipse((0,0,w-1,h-1),fill=255)
    if photo is not None:
        with Image.open(photo) as src:
            crop=ImageOps.fit(ImageOps.exif_transpose(src).convert('RGB'),(w,h),Image.Resampling.LANCZOS)
        im.paste(crop,(x,y),mask)
    else:
        # Pas d'image inventée ni de reprise automatique non autorisée.
        d.ellipse((x,y,x+w,y+h),fill=BG)
        fit(d,label,(114,630,386,110),size=44,minimum=25,kind='headline',color=CREAM)

def render(items,folder,day,*,illustrations=None,proofs=None):
    if len(items)!=5:raise ValueError('Cinq actualités requises')
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    if illustrations is not None and any(k not in illustrations for k in ['cover',*(x['url'] for x in items)]):raise ValueError('Illustration manquante')
    illustrations=illustrations or {}
    names=[]
    for i in range(6):
        im=Image.new('RGB',(W,H),BG);d=ImageDraw.Draw(im)
        d.text((50,40),'illy',font=face(52,'script'),fill=CREAM,anchor='lt')
        d.text((132,44),'ILLYADERA / NEWS',font=face(30,'bold'),fill=CREAM,anchor='lt')
        d.text((132,81),'LE FIL DU 9e ART',font=face(20,'bold'),fill=CREAM,anchor='lt')
        d.text((1028,52),f'{i+1:02d}/06',font=face(25,'mono'),fill=CREAM,anchor='rt')
        for k in range(6):
            x=858+k*28;d.rectangle((x,90,x+20,96),fill=YELLOW if i==k else MUTED)
        if i==0:
            d.text((50,158),'L’ESSENTIEL DE LA SEMAINE',font=face(24,'bold'),fill=YELLOW,anchor='lt')
            fit(d,'LES 5 ACTUS',(50,210,980,116),size=110,minimum=75,kind='headline')
            fit(d,'DU 9e ART',(50,320,980,115),size=110,minimum=75,kind='headline',color=YELLOW)
            label='CHAQUE SEMAINE';body='La semaine BD, manga et comics en cinq informations.'
            mark(im,illustrations.get('cover'),'BD / MANGA / COMICS')
        else:
            item=items[i-1]
            d.text((50,158),f'{i:02d}',font=face(41,'headline'),fill=YELLOW,anchor='lt')
            d.text((126,174),item['theme'],font=face(26,'bold'),fill=CREAM,anchor='lt')
            fit(d,item['title'],(50,238,980,200),size=83,minimum=43,kind='headline',leading=1.03)
            label='À RETENIR';body=item['body']
            mark(im,illustrations.get(item['url']),item['theme'])
            fit(d,('TITRE RELAYÉ / ' if item.get('quote') else 'SOURCE / ')+item['source'],(628,1136,394,78),size=25,minimum=20,kind='bold',color=YELLOW)
        d.line((628,513,1026,513),fill=YELLOW,width=5)
        d.text((628,543),label,font=face(23,'bold'),fill=YELLOW,anchor='lt')
        fit(d,body,(628,596,394,518),size=40,minimum=27,leading=1.16)
        if proofs:
            if i==0:note='Montage de visuels documentaires · crédits en légende' if illustrations.get('cover') else 'Édition documentaire · sources en légende'
            elif proofs[i-1].get('etat')=='SANS_VISUEL':note='Information sourcée · sans illustration autorisée'
            else:note='Visuel documentaire : '+proofs[i-1]['correspondance']+' · crédits en légende'
            fit(d,note,(50,1205,976,50),size=22,minimum=16,kind='regular')
        d.line((50,1263,1026,1263),fill=CREAM,width=2)
        d.text((50,1291),day.strftime('%d.%m.%Y')+'  /  BD · MANGA · COMICS',font=face(22,'mono'),fill=CREAM,anchor='lt')
        if i<5:
            d.line((946,1300,1020,1300),fill=CREAM,width=3)
            d.line((996,1280,1020,1300,996,1320),fill=CREAM,width=3)
        else:d.text((1026,1291),'FIN',font=face(24,'bold'),fill=CREAM,anchor='rt')
        name=f'{i+1:02d}_actus.png';im.save(folder/name,optimize=True);names.append(name)
    return names
