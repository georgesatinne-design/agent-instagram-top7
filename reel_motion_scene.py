"""A persistent, independent layer scene: authenticated evidence, comparison,
relation and spoken emphasis have separate temporal states. No generated art.
Geometry is chosen by a constrained layout, not arbitrary model coordinates.
"""
from PIL import Image,ImageDraw,ImageOps
from reel_manual import need
from reel_voice_language import tokens
from reel_film_grammar import label,smooth
from reel_pilot import INK,YELLOW

def validate_scene(shot,g,words,lo,hi,regions,allowed):
    need(shot['move']=='hold' and regions is not None and allowed is not None,'Scène exige un plan stable')
    target=g.get('target_region')
    need(target in allowed and target!=shot['region'],'Seconde preuve non documentée')
    need(g.get('relation') in ('none','link'),'Relation inconnue')
    # A connector denotes a documented comparison, never causation.
    need(g.get('relation')!='link' or regions[target]['asset']==regions[shot['region']]['asset'],'Lien entre archives non justifié')
    need(g.get('entry') in ('fade','slide'),'Entrée inconnue')
    text=g.get('text','');phrase=tokens(text)
    key=tokens(g.get('text_anchor',''))
    need(isinstance(text,str) and 1<=len(phrase)<=4 and len(text)<=32,'Texte de scène trop long')
    need(len(key)==1 and words.count(key[0])==1,'Ancre de texte ambiguë')
    at=words.index(key[0])
    need(lo<=at<hi and any(words[i:i+len(phrase)]==phrase and i+len(phrase)-1==at for i in range(lo,hi-len(phrase)+1)),'Texte absent à cette ancre')
    need(at>=words.index(tokens(g['anchor'])[0]),'Texte avant la révélation')

def place(im,art,box,alpha=1.,dy=0):
    x,y,w,h=box
    tile=ImageOps.contain(art,(w,h),Image.Resampling.LANCZOS)
    left=x+(w-tile.width)//2;top=y+(h-tile.height)//2+dy
    if alpha>=1:im.paste(tile,(left,top))
    elif alpha>0:
        im.paste(Image.blend(im.crop((left,top,left+tile.width,top+tile.height)),tile,alpha),(left,top))
    return left,top,left+tile.width,top+tile.height

def scene_layout(main,second,u):
    # Portrait pairs are read side by side; wide panels are stacked. The first
    # proof begins large and moves continuously into its final position.
    side=main.width/main.height<.94 and second.width/second.height<.94
    initial=(25,365,920,710)
    first,other=((25,365,445,710),(505,365,445,710)) if side else ((40,365,890,320),(40,755,890,330))
    first=tuple(round(a+(b-a)*u) for a,b in zip(initial,first))
    return first,other,side

def render_scene(im,main,second,g,t):
    u=smooth((t-g['at'])/.32)
    first,other,side=scene_layout(main,second,u)
    a=place(im,main,first)
    if t>=g['at']:
        b=place(im,second,other,u,round(25*(1-u)) if g['entry']=='slide' else 0)
        if g['relation']=='link':
            dr=ImageDraw.Draw(im)
            if side:
                y=720;x0=a[2]+8;x1=b[0]-8
                if x1>x0:
                    z=round(x0+(x1-x0)*u)
                    dr.line((x0,y,z,y),fill=INK,width=5);dr.ellipse((z-5,y-5,z+5,y+5),fill=YELLOW)
            else:
                x=485;y0=a[3]+8;y1=b[1]-8
                if y1>y0:
                    z=round(y0+(y1-y0)*u)
                    dr.line((x,y0,x,z),fill=INK,width=5);dr.ellipse((x-5,z-5,x+5,z+5),fill=YELLOW)
    if t>=g['text_at']:
        u2=smooth((t-g['text_at'])/.2)
        layer=im.copy();label(layer,g['text'],320,51,max_lines=1,color=INK,width=760)
        box=(80,270,890,356)
        im.paste(Image.blend(im.crop(box),layer.crop(box),u2),box)
