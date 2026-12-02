"""Graphical information reveals, with real speech anchors and documented words.
No recreated archive, no inferred diagram facts, no fixed slideshow template.
"""
from PIL import Image,ImageDraw
from reel_manual import need
from reel_voice_language import tokens
from reel_film_grammar import label,smooth
from reel_pilot import YELLOW,INK

def validate_graphic(shot,words,lo,hi):
    g=shot.get('graphic')
    if g is None:return
    need(isinstance(g,dict) and g.get('kind') in ('emphasis','second_proof'),'Graphisme inconnu')
    need(isinstance(g.get('why'),str) and g['why'].strip(),'Graphisme sans intention')
    key=tokens(g.get('anchor',''))
    need(len(key)==1 and words.count(key[0])==1,'Ancre graphique ambiguë')
    need(lo<=words.index(key[0])<hi,'Ancre graphique hors plan')
    if g['kind']=='second_proof':
        need(shot['move']=='compare','Révélation sans comparaison documentée')
    else:
        text=g.get('text','');need(isinstance(text,str) and 1<=len(text.split())<=5 and len(text)<=42,'Texte graphique trop long')
        phrase=tokens(text)
        need(bool(phrase) and any(words[i:i+len(phrase)]==phrase for i in range(len(words)-len(phrase)+1)),'Texte graphique non prononcé')
def resolve_graphic(shot,events,index,start,end):
    g=shot.get('graphic')
    if not g:return None
    t=next((x['at'] for x in events if x['kind']==f'graphic_{index}'),None)
    need(t is not None and start<=t<end,'Ancre graphique non mesurée dans le plan')
    return {**g,'at':t}
def progress(g,t):
    return smooth((t-g['at'])/.24) if g else 1.
def emphasis(im,g,t):
    if not g or g['kind']!='emphasis' or t<g['at']:return
    # Reserved strip outside proof; type and underline are graphics, never an alteration of the artwork.
    u=progress(g,t)
    layer=Image.new('RGB',im.size,im.getpixel((0,0)))
    label(layer,g['text'],324,62,max_lines=1,color=INK,width=760)
    dr=ImageDraw.Draw(layer);span=round(300*u)
    dr.rounded_rectangle((485-span//2,374,485+span//2,380),radius=3,fill=YELLOW)
    box=(80,270,890,395);im.paste(Image.blend(im.crop(box),layer.crop(box),u),box)
def second_proof(im,art,fit,box,g,t):
    if not g:
        fit(im,art,box);return
    if t<g['at']:return
    layer=im.copy();fit(layer,art,box)
    x,y,w,h=box;rect=(x,y,x+w,y+h)
    im.paste(Image.blend(im.crop(rect),layer.crop(rect),progress(g,t)),rect)
