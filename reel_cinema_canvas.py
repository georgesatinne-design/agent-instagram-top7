"""A new continuous visual stage, not a slideshow or photo-per-sentence.
Real archive objects, speech-triggered changes of state and semantic relations.
"""
import math
from difflib import SequenceMatcher
from functools import lru_cache
from PIL import Image,ImageDraw,ImageFont
from reel_proof_geometry_v13 import ProofTransform
from reel_voice_language import tokens
W,H=540,960
INK='#21172e';PAPER='#fff1d2';GOLD='#f6cc58';WHITE='#fff9ed';MUTED='#bba8c7'
def need(ok,msg):
    if not ok:raise ValueError(msg)
def smooth(t):
    t=max(0.,min(1.,t));return t*t*(3-2*t)
def mix(a,b,u):return tuple(x+(y-x)*u for x,y in zip(a,b))
@lru_cache(maxsize=48)
def font(size,bold=True):
    return ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans'+('-Bold' if bold else '')+'.ttf',size)
def textfit(draw,text,box,maximum,minimum,colour=WHITE,align='center',lines=2):
    x,y,w,h=box
    for z in range(maximum,minimum-1,-1):
        f=font(z);rows=[];line=''
        for word in text.split():
            test=(line+' '+word).strip()
            if line and draw.textlength(test,font=f)>w:rows.append(line);line=word
            else:line=test
        rows.append(line);step=round(z*1.17)
        if len(rows)>lines or step*len(rows)>h or max(draw.textlength(r,font=f) for r in rows)>w:continue
        yy=y+(h-step*len(rows))/2
        for line in rows:
            xx=x+(w-draw.textlength(line,font=f))/2 if align=='center' else x
            draw.text((xx,yy),line,font=f,fill=colour);yy+=step
        return
    raise ValueError('Texte hors zone : '+text)
def fit_ok(text,box,maximum=28,minimum=16,lines=2):
    try:textfit(ImageDraw.Draw(Image.new('RGB',(W,H))),text,box,maximum,minimum,lines=lines);return True
    except ValueError:return False
def title_fits(text):return fit_ok(text,(40,141,405,69),32,24)
def speech_map(story,heard):
    expected=[];offsets=[]
    for b in story['beats']:
        offsets.append(len(expected));expected.extend(tokens(b['text']))
    actual=[]
    for w in heard:
        for t in tokens(w['word']):actual.append((t,float(w['start']),float(w['end'])))
    found={}
    for m in SequenceMatcher(None,expected,[w[0] for w in actual],autojunk=False).get_matching_blocks():
        for i in range(m.size):found[m.a+i]=actual[m.b+i]
    return offsets,found
def timed_graph(story,v,heard,duration):
    from reel_semantic_planner import align
    beats=[{'text':b['text'],'role':'hook' if i==0 else 'story'} for i,b in enumerate(story['beats'])]
    timed,coverage=align(beats,heard,duration,1)
    need(coverage>=.90,'Diction/alignement insuffisant')
    offsets,found=speech_map(story,heard);times=[0.]
    for e in v['events'][1:]:
        base=offsets[e['beat']];lo=base+e['lo'];hi=base+e['hi']
        # Actual recognized end of the phrase, not estimated reading speed.
        last=hi-1
        if last in found:at=found[last][2]
        else:
            end=base+len(tokens(story['beats'][e['beat']]['text']))
            match=next((found[j][1] for j in range(hi,end) if j in found),None)
            need(match is not None,'Extrait non reconnu : '+e['label']);at=match
        need(at>=times[-1] and at<duration-.22,'Événement trop tardif ou désordonné')
        times.append(at)
    return timed,times,coverage
def center(b):return (b[0]+b[2]/2,b[1]+b[3]/2)
def rect_px(im,r):return tuple(round(x*n/1000) for x,n in zip(r,(im.width,im.height,im.width,im.height)))
def semantic_layout(language,ids,events,focus):
    """Layout recomputed as the story develops. A focal object stays large;
    previous context remains spatially available, not exchanged for a slide."""
    n=len(ids);focus=focus if focus in ids else ids[-1]
    if n==1:return {ids[0]:(44,228,402,360)}
    if language=='timeline':
        # The time path grows; current item is the large focal evidence.
        past=[i for i in ids if i!=focus];result={focus:(124,355,322,245)}
        for j,i in enumerate(past):result[i]=(65+j*min(95,355/max(1,len(past))),224,88,102)
        return result
    if language=='transformation' and n==2:
        return {ids[0]:(42,259,190,268),ids[1]:(263,259,183,268)}
    if language=='relationship' and n==2:
        return {ids[0]:(42,228,258,335),ids[1]:(321,331,124,154)}
    # Large central proof/concept, with earlier entities arranged as a compact
    # context strip. Different event roles change the central focal object.
    past=[i for i in ids if i!=focus]
    result={focus:(51,340,386,265)}
    gap=9;ww=min(184,(402-gap*(len(past)-1))/max(1,len(past)))
    xx=44+(402-(ww*len(past)+gap*(len(past)-1)))/2
    for j,i in enumerate(past):result[i]=(xx+j*(ww+gap),222,ww,102)
    return result
def line_partial(draw,a,b,u,color=GOLD,width=2,arrow=False):
    x,y=mix(a,b,u);draw.line((a[0],a[1],x,y),fill=color,width=width)
    if arrow and u>.92:
        angle=math.atan2(y-a[1],x-a[0])
        draw.polygon([(x,y),(x-10*math.cos(angle-.46),y-10*math.sin(angle-.46)),(x-10*math.cos(angle+.46),y-10*math.sin(angle+.46))],fill=color)
    else:draw.ellipse((x-2,y-2,x+2,y+2),fill=color)
class Cinema:
    def __init__(self,story,v,images,regions,timed,times):
        self.story=story;self.v=v;self.images=images;self.regions=regions;self.timed=timed;self.times=times
        self.duration=timed[-1]['end'];self.events=v['events'];self.states=[]
        nodes=[];focus=0;transforms={}
        for i,e in enumerate(self.events):
            if e['action'] in ('focus','rotate'):
                focus=e['target'];transforms={**transforms,focus:{'region':e['region'],'angle':180 if e['action']=='rotate' else 0,'event':i}}
            else:
                nodes=nodes+[i];focus=i
            self.states.append({'nodes':nodes[:],'focus':focus,'transforms':dict(transforms),'layout':semantic_layout(v['language'],nodes,self.events,focus)})
        need(title_fits(v['title']),'Titre trop dense')
    def state(self,t):
        i=max((j for j,at in enumerate(self.times) if at<=t),default=0);current=self.states[i]
        prev=self.states[max(0,i-1)];u=smooth((t-self.times[i])/.55) if i else 1.
        geometry={}
        for n,b in current['layout'].items():
            if n in prev['layout']:geometry[n]=(mix(prev['layout'][n],b,u),1.)
            else:geometry[n]=(mix((b[0],b[1]+18,b[2],b[3]),b,u),u)
        return i,current,prev,geometry,u
    @lru_cache(maxsize=180)
    def archive(self,aid,crop,box,angle):
        source=self.images[aid];tr=ProofTransform(source.size,rect_px(source,crop),box,angle)
        return tr.raster(source)
    def node(self,im,n,box,alpha,t,current,prev,u):
        e=self.events[n];x,y,w,h=box;layer=Image.new('RGBA',(W,H));d=ImageDraw.Draw(layer)
        active=current['focus']==n
        colour=GOLD if active else WHITE
        if e['asset']!='none':
            crop=(0,0,1000,1000);angle=0.
            r=self.regions.get(e['region'])
            if r:crop=tuple(r['crop'])
            transform=current['transforms'].get(n)
            before=prev['transforms'].get(n)
            if transform:
                target=tuple(self.regions[transform['region']]['crop']);old=tuple(self.regions[before['region']]['crop']) if before else crop
                crop=tuple(round(q) for q in mix(old,target,u)) if transform!=before else target
                angle=(before['angle'] if before else 0)+((transform['angle']-(before['angle'] if before else 0))*u if transform!=before else 0)
            lh=40 if h>150 else 28
            avail=max(25,h-lh-4)
            tile,xy=self.archive(e['asset'],tuple(crop),tuple(round(q,1) for q in (x+2,y+1,w-4,avail)),round(angle,1))
            layer.alpha_composite(tile,xy)
            if h>=150:textfit(d,e['label'],(x+2,y+h-lh,w-4,lh),24 if active else 18,13,colour,lines=2)
            elif fit_ok(e['label'],(0,0,w-4,lh),18,13):textfit(d,e['label'],(x+2,y+h-lh,w-4,lh),18,13,colour,lines=2)
            if active and transform and self.events[transform['event']]['action']=='focus':
                # The exact documented crop itself is the demonstrated detail;
                # no invented arrows inside the artwork.
                d.line((x+3,y+avail+2,x+w-3,y+avail+2),fill=GOLD,width=2)
        else:
            # Typography and graphic form, explicitly not a recreated archive.
            kind=self.v['language']
            if kind=='timeline':
                d.ellipse((x+w/2-5,y+5,x+w/2+5,y+15),fill=GOLD)
                d.line((x+8,y+18,x+w-8,y+18),fill=MUTED,width=1)
            elif kind=='relationship':
                d.arc((x+4,y+4,x+w-4,y+h-4),200,340,fill=GOLD if active else MUTED,width=2)
            elif kind=='transformation':
                d.line((x+6,y+h-9,x+w-6,y+h-9),fill=GOLD,width=3)
            else:
                d.line((x+7,y+12,x+7,y+h-12),fill=GOLD if active else MUTED,width=3)
            label=e['label'];box=(x+12,y+15,w-24,h-30)
            if not active and not fit_ok(label,(0,0,w-24,h-30),21,14):
                # Preserve the concept's principal spoken term instead of shrinking below legibility.
                label=max(label.split(),key=len)
                if not fit_ok(label,(0,0,w-24,h-30),21,14):label=''
            if label:textfit(d,label,box,42 if active else 21,14,colour)
        if alpha<1:layer.putalpha(layer.getchannel('A').point(lambda q:round(q*alpha)))
        im.alpha_composite(layer)
    def frame(self,t,captions=True):
        i,cur,prev,geo,u=self.state(t)
        im=Image.new('RGBA',(W,H),INK);d=ImageDraw.Draw(im)
        textfit(d,'ANECDOTE '+self.story['genre'],(42,112,402,26),17,16,GOLD,lines=1)
        if i==0:textfit(d,self.v['title'],(42,142,402,72),32,24,WHITE)
        else:
            # The active concept becomes a short spoken signpost, not a repeated title card.
            textfit(d,self.events[i]['label'],(42,146,402,63),32,22,GOLD)
        if self.v['language']=='timeline':
            d.line((55,330,442,330),fill=MUTED,width=2)
            for n,(b,a) in geo.items():
                if n!=cur['focus']:
                    cx=b[0]+b[2]/2;d.ellipse((cx-4,326,cx+4,334),fill=GOLD)
        # Draw meaningful relationships before compositing objects. No line through art.
        for j,e in enumerate(self.events[:i+1]):
            if j==0 or e['action'] in ('focus','rotate') or j not in geo or e['target'] not in geo:continue
            a,b=geo[e['target']][0],geo[j][0];p,q=center(a),center(b)
            dx,dy=q[0]-p[0],q[1]-p[1]
            def edge(c,box,sign):
                den=max(abs(dx)/(box[2]/2),abs(dy)/(box[3]/2),.001)
                return c[0]+sign*dx/den,c[1]+sign*dy/den
            start,end=edge(p,a,1),edge(q,b,-1)
            if (end[0]-start[0])*dx+(end[1]-start[1])*dy<=0:continue
            line_partial(d,start,end,smooth((t-self.times[j])/.5),GOLD if e['action']!='reveal' else MUTED,3,e['action']=='advance')
        for n,(b,a) in geo.items():self.node(im,n,b,a,t,cur,prev,u)
        if captions:
            current=next((b for b in reversed(self.timed) if b['start']<=t),self.timed[0])
            cap=next((c for c in reversed(current['captions']) if c['start']<=t),None)
            if cap:textfit(ImageDraw.Draw(im),cap['text'],(40,652,405,78),30,25,WHITE)
        return im.convert('RGB')
    def audit(self):
        for t in (0.,*self.times,*(min(self.duration-.03,x+.7) for x in self.times)):
            self.frame(t)
            _,_,_,geo,_=self.state(t)
            for x,y,w,h in [v[0] for v in geo.values()]:
                need(39<=x and y>=220 and x+w<=451 and y+h<=650,'Objet hors zone')
        for a,b in zip(self.states,self.states[1:]):need(set(a['nodes'])<=set(b['nodes']),'Disparition d’un objet')
        return {'engine':'cinema-semantic-v1','events':len(self.times),'persistent_objects':len(self.states[-1]['nodes']),'actions':[e['action'] for e in self.events],'image_swaps':0,'reveals':self.times,'language':self.v['language'],'artistic_validated':False,'publication_allowed':False}
