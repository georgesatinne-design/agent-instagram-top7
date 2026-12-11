"""Motion design 2.5D et couverture éditoriale.
Les couches photographiques proviennent de la même archive; aucun détourage
inventé, aucune reconstruction de personnage, aucune image générative.
"""
from functools import lru_cache
from PIL import Image,ImageDraw,ImageOps,ImageFilter,ImageEnhance

def layered_scene(art,progress,variant,genre):
    from reel_studio import W,H,NIGHT,YELLOW,CREAM,cover,ease
    t=ease(progress)
    # Fond flou indépendant, photo nette au premier plan, cadre mobile et ombre.
    low=cover(art,(180,205),1.08+.10*t,.42+.14*t,.5)
    low=ImageEnhance.Brightness(low.filter(ImageFilter.GaussianBlur(5))).enhance(.50)
    bg=low.resize((W,790),Image.Resampling.BILINEAR)
    im=Image.new('RGB',(W,H),NIGHT);im.paste(bg,(0,112));d=ImageDraw.Draw(im)
    d.polygon(((0,710),(720,555),(720,902),(0,902)),fill=NIGHT)
    if variant==1:
        card=cover(art,(575,545),1.08+.12*t,.28+.36*t,.5)
    else:
        card=ImageOps.contain(art,(584,625),Image.Resampling.BILINEAR)
        factor=.96+.04*t
        card=card.resize((max(1,round(card.width*factor)),max(1,round(card.height*factor))),Image.Resampling.BILINEAR)
    x=(W-card.width)//2+round((t-.5)*(28 if variant==1 else 12))
    y=490-card.height//2+round((.5-t)*24)
    d.rounded_rectangle((x+10,y+13,x+card.width+19,y+card.height+22),radius=8,fill='#190C24')
    d.rectangle((x-6,y-6,x+card.width+6,y+card.height+6),fill=CREAM)
    im.paste(card,(x,y))
    d=ImageDraw.Draw(im)
    if genre=='COMICS':
        d.polygon(((x-6,y-6),(x+50,y-6),(x-6,y+50)),fill=YELLOW)
    elif genre=='MANGA':
        d.line((x-12,y,x-12,y+card.height),fill=YELLOW,width=3)
    else:d.line((x-6,y+card.height+9,x+card.width+6,y+card.height+9),fill=YELLOW,width=5)
    return im

def cover_frame(art,hook,genre):
    from reel_studio import W,H,NIGHT,YELLOW,CREAM,face,wrap
    # Tous les éléments importants restent dans la zone centrale carrée
    # et a fortiori dans un recadrage 3:4 de la grille.
    import re
    hook=re.sub(r'\s+([?!:;])',r'\1',hook)
    im=Image.new('RGB',(W,H),NIGHT);d=ImageDraw.Draw(im)
    photo=ImageOps.contain(art,(600,365),Image.Resampling.LANCZOS)
    x=(W-photo.width)//2;y=285+(365-photo.height)//2
    d.rectangle((x-8,y-8,x+photo.width+8,y+photo.height+8),fill=YELLOW)
    im.paste(photo,(x,y));d=ImageDraw.Draw(im)
    d.rounded_rectangle((60,244,660,294),radius=12,fill=NIGHT)
    d.text((360,269),'ANECDOTE DU 9e ART  /  '+genre,font=face(23),fill=YELLOW,anchor='mm')
    d.rounded_rectangle((48,650,672,920),radius=22,fill=YELLOW)
    for size in range(58,29,-2):
        f=face(size);lines=wrap(d,hook,f,552)
        if len(lines)<=4 and len(lines)*round(size*1.12)<=218 and all(d.textlength(z,font=f)<=552 for z in lines):break
    else:raise ValueError('Accroche couverture hors gabarit')
    line_height=round(size*1.12);top=785-len(lines)*line_height//2
    for i,line in enumerate(lines):d.text((360,top+i*line_height),line,font=f,fill=NIGHT,anchor='mt')
    d.text((360,960),'Illyadera',font=face(32,'script'),fill=CREAM,anchor='mm')
    return im
