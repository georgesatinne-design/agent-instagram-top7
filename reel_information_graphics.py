"""Graphical information reveals, with real speech anchors and documented words.
No recreated archive, no inferred diagram facts, no fixed slideshow template.
"""
from PIL import Image,ImageDraw
from reel_manual import need
from reel_voice_language import tokens
from reel_film_grammar import label,smooth
from reel_pilot import YELLOW,INK,font

def validate_graphic(shot,words,lo,hi,regions=None,allowed=None):
    g=shot.get('graphic')
    if g is None:return
    need(isinstance(g,dict) and g.get('kind') in ('emphasis','second_proof','sequence','focus','scene'),'Graphisme inconnu')
    need(isinstance(g.get('why'),str) and g['why'].strip(),'Graphisme sans intention')
    if g['kind']=='sequence':
        need(shot['move']=='hold','Construction progressive sur cadrage stable')
        steps=g.get('steps',[])
        need(isinstance(steps,list) and 2<=len(steps)<=3,'Deux ou trois informations successives requises')
        indexes=[];seen=set()
        for step in steps:
            need(isinstance(step,dict),'Étape invalide')
            key=tokens(step.get('anchor',''));phrase=tokens(step.get('text',''))
            need(len(key)==1 and words.count(key[0])==1,'Ancre de construction ambiguë')
            at=words.index(key[0]);indexes.append(at)
            need(lo<=at<hi and 1<=len(phrase)<=4 and len(step['text'])<=32,'Étape hors plan ou trop longue')
            need(tuple(phrase) not in seen,'Répétition graphique');seen.add(tuple(phrase))
            need(any(words[i:i+len(phrase)]==phrase and i+len(phrase)-1==at for i in range(lo,hi-len(phrase)+1)),'Information non prononcée à cette ancre')
        need(all(a<b for a,b in zip(indexes,indexes[1:])),'Étapes hors ordre oral')
        return
    key=tokens(g.get('anchor',''))
    need(len(key)==1 and words.count(key[0])==1,'Ancre graphique ambiguë')
    need(lo<=words.index(key[0])<hi,'Ancre graphique hors plan')
    if g['kind']=='scene':
        from reel_motion_scene import validate_scene
        validate_scene(shot,g,words,lo,hi,regions,allowed)
    elif g['kind']=='second_proof':
        need(shot['move']=='compare','Révélation sans comparaison documentée')
    elif g['kind']=='focus':
        need(shot['move']=='hold' and regions is not None and allowed is not None,'Annotation sans cadrage stable documenté')
        target=g.get('target_region');need(target in allowed and target!=shot['region'],'Détail non documenté')
        base=regions[shot['region']];sub=regions[target];a,b,c,d=base['box'];x,y,z,w=sub['box']
        need(base['asset']==sub['asset'] and a<=x<z<=c and b<=y<w<=d,'Détail extérieur à la preuve')
    else:
        text=g.get('text','');need(isinstance(text,str) and 1<=len(text.split())<=5 and len(text)<=42,'Texte graphique trop long')
        phrase=tokens(text)
        need(bool(phrase) and any(words[i:i+len(phrase)]==phrase for i in range(len(words)-len(phrase)+1)),'Texte graphique non prononcé')
def graphic_events(shot,index):
    g=shot.get('graphic')
    if not g:return []
    if g['kind']=='sequence':return [{'word':s['anchor'],'kind':f'graphic_{index}_{j}'} for j,s in enumerate(g['steps'])]
    if g['kind']=='scene':
        return [{'word':g['anchor'],'kind':f'graphic_{index}'},{'word':g['text_anchor'],'kind':f'graphic_text_{index}'}]
    return [{'word':g['anchor'],'kind':f'graphic_{index}'}]

def resolve_graphic(shot,events,index,start,end):
    g=shot.get('graphic')
    if not g:return None
    if g['kind']=='sequence':
        steps=[]
        for j,s in enumerate(g['steps']):
            t=next((x['at'] for x in events if x['kind']==f'graphic_{index}_{j}'),None)
            need(t is not None and start<=t<end,'Étape sans ancre mesurée')
            steps.append({**s,'at':t})
        need(all(a['at']<b['at'] for a,b in zip(steps,steps[1:])),'Construction acoustique désordonnée')
        return {**g,'steps':steps}
    t=next((x['at'] for x in events if x['kind']==f'graphic_{index}'),None)
    need(t is not None and start<=t<end,'Ancre graphique non mesurée dans le plan')
    if g['kind']=='scene':
        label_at=next((x['at'] for x in events if x['kind']==f'graphic_text_{index}'),None)
        need(label_at is not None and start<=label_at<end,'Texte de scène sans ancre mesurée')
        return {**g,'at':t,'text_at':label_at}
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

def graphic_times(g):
    if not g:return []
    if g['kind']=='sequence':return [s['at'] for s in g['steps']]
    if g['kind']=='scene':return [g['at'],g['text_at']]
    return [g['at']]

def sequence(im,g,t):
    if not g or g['kind']!='sequence':return
    # Reserved lower strip, independent of both archive and subtitles.
    for j,s in enumerate(g['steps']):
        if t<s['at']:continue
        y=875+j*70;u=progress(s,t)
        layer=im.copy();d=ImageDraw.Draw(layer)
        d.ellipse((91,y-7,107,y+9),fill=INK)
        # Exact spoken terms, no implied causality or invented figures.
        d.line((99,y+14,99,y+48),fill=YELLOW,width=5) if j+1<len(g['steps']) and t>=g['steps'][j+1]['at'] else None
        label(layer,s['text'],y,46,max_lines=1,color=INK,width=710)
        box=(80,y-30,890,y+45);im.paste(Image.blend(im.crop(box),layer.crop(box),u),box)

def focus(im,g,t,base,sub,rect):
    if not g or g['kind']!='focus' or t<g['at']:return
    a,b,c,d=base;x,y,z,w=sub;left,top,right,bottom=rect
    X=lambda n:round(left+(n-a)/(c-a)*(right-left))
    Y=lambda n:round(top+(n-b)/(d-b)*(bottom-top))
    x0,y0,x1,y1=X(x),Y(y),X(z),Y(w)
    # Thin external outline, no filled mask over the detail. Explicit graphic overlay.
    layer=im.copy();dr=ImageDraw.Draw(layer)
    dr.rectangle((max(0,x0-5),max(0,y0-5),min(im.width-1,x1+5),min(im.height-1,y1+5)),outline=INK,width=4)
    dr.rectangle((max(0,x0-9),max(0,y0-9),min(im.width-1,x1+9),min(im.height-1,y1+9)),outline=YELLOW,width=4)
    im.paste(Image.blend(im,layer,progress(g,t)))
