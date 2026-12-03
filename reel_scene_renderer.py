"""Shot-based documentary cinematography. Physical evidence occupies the stage.
No old accumulating word graph or recurring photo card. Operations are real
pixel transformations, evidence comparisons and a measured date diagram.
"""
import math
from functools import lru_cache
from PIL import Image,ImageDraw,ImageFont
from reel_proof_geometry_v13 import ProofTransform
from reel_cinema_canvas import textfit,fit_ok,font,smooth,mix,rect_px,speech_map
from reel_voice_language import tokens
from reel_semantic_planner import align
W,H=540,960
INK='#21172e';PAPER='#fff1d2';GOLD='#f6cc58';WHITE='#fff9ed';MUTED='#bba8c7'
STAGE=(40,208,405,420)
def need(ok,msg):
    if not ok:raise ValueError(msg)
def schedule(story,contract,heard,duration):
    beats=[{'text':b['text'],'role':'hook' if i==0 else 'story'} for i,b in enumerate(story['beats'])]
    timed,coverage=align(beats,heard,duration,1)
    need(coverage>=.90,'Diction non alignée')
    if contract['kind']=='panel_sequence':
        need(len(timed)==len(contract['steps']),'Correspondance cases/voix absente')
        return timed,[0.,timed[1]['start'],timed[1]['start'],timed[-2]['start'],timed[-1]['start']],coverage
    index=story.get('action_index',2)
    offsets,found=speech_map(story,heard);spoken=tokens(story['beats'][index]['text']);target=tokens(story['anchor'])
    hits=[j for j in range(len(spoken)-len(target)+1) if spoken[j:j+len(target)]==target]
    need(len(hits)==1,'Ancre de réalisation ambiguë')
    start=offsets[index]+hits[0];stop=start+len(target)
    matched=[found[j] for j in range(start,stop) if j in found]
    # Accept only explicitly established French homophones, and only the
    # measured word position, not an estimated timestamp.
    if not matched and contract['kind']=='rotation' and target in (['retournez'],['retourner'],['tournez'],['tourner']):
        alternative={'retournez':'retourner','retourner':'retournez','tournez':'tourner','tourner':'tournez'}[target[0]]
        candidates=[(float(w['start']),float(w['end'])) for w in heard if tokens(w['word'])==[alternative] and timed[index]['start']-.05<=float(w['start'])<timed[index]['end']]
        if len(candidates)==1:matched=[(alternative,*candidates[0])]
    need(matched,'Action non reconnue dans l’audio')
    at=matched[0][1]
    need(timed[index]['start']-.05<=at<timed[index]['end'] and duration-at>=1.2,'Temps de démonstration insuffisant')
    return timed,[0.,timed[1]['start'] if index>1 else min(at,timed[index]['start']),at,timed[index+1]['start'],timed[-1]['start']],coverage
def progress(t,at,d=.65):return smooth((t-at)/d)
class Film:
    def __init__(self,story,contract,images,regions,timed,times):
        self.story=story;self.contract=contract;self.images=images;self.regions=regions;self.timed=timed;self.times=times
        self.duration=timed[-1]['end'];self.kind=contract['kind']
        need(self.kind in ('rotation','inspection','comparison','chronology','panel_sequence'),'Action inconnue')
        need(not story['headline'] or fit_ok(story['headline'],(0,0,405,75),35,24),'Ouverture illisible')
        if self.kind=='rotation':
            r=regions[contract['region']]
            need(r['asset']==contract['asset'] and r['rotatable'],'Rotation non autorisée')
        self.source=self.images[contract['asset']]
        if self.kind=='panel_sequence':
            need(len(timed)==len(contract['steps']) and all(regions[x['region']]['asset']==contract['asset'] for x in contract['steps']),'Planche mal appariée')
    def region(self,key):
        if key=='none':return (0,0,1000,1000)
        return tuple(self.regions[key]['crop'])
    @lru_cache(maxsize=240)
    def raster(self,aid,crop,box,angle=0):
        src=self.images[aid];tr=ProofTransform(src.size,rect_px(src,crop),box,angle)
        tile,xy=tr.raster(src);return tile,xy,tr
    def evidence(self,im,aid,crop,box,angle=0,shadow=True):
        tile,xy,tr=self.raster(aid,tuple(round(x) for x in crop),tuple(round(x,1) for x in box),round(angle,1))
        if shadow:
            dr=ImageDraw.Draw(im);dr.rectangle((xy[0]+4,xy[1]+6,xy[0]+tile.width+4,xy[1]+tile.height+6),fill='#140e1b')
        im.alpha_composite(tile,xy)
        return tr
    def graphic_text(self,im,text,box,maximum=30,minimum=18,colour=WHITE,lines=1):
        textfit(ImageDraw.Draw(im),text,box,maximum,minimum,colour,lines=lines)
    def geometry(self,t):
        a=self.times[2];b=self.times[3];end=self.times[4]
        if self.kind=='panel_sequence':
            i=max(i for i,beat in enumerate(self.timed) if beat['start']<=t)
            return {'index':i,'crop':self.region(self.contract['steps'][i]['region']),'angle':0}
        if self.kind=='rotation':
            # Hold the SAME drawing in a generous viewport during the flip.
            # Only AFTER its new reading is visible, show the two orientations.
            angle=180*progress(t,a,.75)
            compare=progress(t,max(a+1.25,b+.8),.55)
            return {'angle':angle,'compare':compare,'crop':self.region(self.contract['region'])}
        if self.kind=='inspection':
            u=progress(t,a,.7)
            return {'crop':mix(self.region(self.contract['region']),self.region(self.contract['second_region']),u),'angle':0}
        if self.kind=='comparison':return {'compare':progress(t,a,.5),'angle':0}
        return {'time':progress(t,a,max(.8,min(2.2,b-a))),'angle':0}
    def rotation(self,im,t,g):
        aid=self.contract['asset'];crop=g['crop'];angle=g['angle'];u=g['compare']
        # The rotation is fully legible; the second orientation is the same
        # exact raster, not an AI reconstruction or a swapped illustration.
        if u<=.01:
            self.evidence(im,aid,crop,STAGE,angle)
            if t>=self.times[2]:
                d=ImageDraw.Draw(im);d.arc((166,165,326,325),190,190+round(angle),fill=GOLD,width=4)
                self.graphic_text(im,str(round(angle))+'°',(150,173,190,40),25,20,GOLD)
        else:
            top=(54,210,380,195)
            bottom=mix(STAGE,(54,430,380,195),u)
            # Keep the rotated result visually continuous; introduce the original
            # orientation as a comparison only after the actual transformation.
            self.evidence(im,aid,crop,bottom,180)
            first=Image.new('RGBA',(W,H));self.evidence(first,aid,crop,top,0,False)
            first.putalpha(first.getchannel('A').point(lambda a:round(a*u)));im.alpha_composite(first)
            if u>.95:
                self.graphic_text(im,'1re lecture',(65,184,360,24),17,16,GOLD)
                self.graphic_text(im,'2e lecture',(65,405,360,24),17,16,GOLD)
    def panel_sequence(self,im,t,g):
        i=g['index'];self.evidence(im,self.contract['asset'],g['crop'],(27,172,433,467))
        d=ImageDraw.Draw(im);n=len(self.contract['steps']);gap=5;w=(405-gap*(n-1))/n
        for k in range(n):
            x=40+k*(w+gap);d.rounded_rectangle((x,635,x+w,641),radius=2,fill=GOLD if k<=i else MUTED)
    def inspection(self,im,t,g):
        self.evidence(im,self.contract['asset'],g['crop'],STAGE)
        if t>=self.times[2]:
            d=ImageDraw.Draw(im)
            d.line((43,624,447,624),fill=GOLD,width=3)
    def comparison(self,im,t,g):
        aid=self.contract['asset'];bid=self.contract['second_asset'];u=g['compare']
        if u<.01:self.evidence(im,aid,(0,0,1000,1000),STAGE)
        else:
            self.evidence(im,aid,(0,0,1000,1000),mix(STAGE,(40,210,405,195),u))
            layer=Image.new('RGBA',(W,H));self.evidence(layer,bid,(0,0,1000,1000),(40,430,405,195),shadow=False)
            layer.putalpha(layer.getchannel('A').point(lambda a:round(a*u)));im.alpha_composite(layer)
            if u>.98:
                d=ImageDraw.Draw(im);d.line((50,418,435,418),fill=GOLD,width=3)
    def chronology(self,im,t,g):
        # The archival image is explicitly contextual; the dates and their
        # distances are the documented information, not an invented picture.
        self.evidence(im,self.contract['asset'],(0,0,1000,1000),(40,215,405,270))
        self.graphic_text(im,'Archive de contexte',(50,480,385,30),18,16,MUTED)
        dates=self.contract['dates'];lo,hi=map(int,(dates[0],dates[-1]));d=ImageDraw.Draw(im);u=g['time']
        y=565;d.line((56,y,427,y),fill=MUTED,width=3);d.line((56,y,56+371*u,y),fill=GOLD,width=5)
        last=-100
        for year in dates:
            x=56+371*(int(year)-lo)/max(1,hi-lo)
            if x>56+371*u+.1:continue
            d.ellipse((x-5,y-5,x+5,y+5),fill=GOLD)
            if x-last>=62 or year==dates[-1]:
                xx=max(40,min(380,x-32));self.graphic_text(im,year,(xx,576,65,35),23,18,GOLD);last=x
    def frame(self,t,captions=True):
        im=Image.new('RGBA',(W,H),INK);self.graphic_text(im,'ANECDOTE '+self.story['genre'],(40,112,405,27),17,16,GOLD)
        if self.story['headline'] and t<min(self.times[1],3.1):self.graphic_text(im,self.story['headline'],(40,143,405,64),35,24,WHITE,2)
        g=self.geometry(t);getattr(self,self.kind)(im,t,g)
        if captions:
            current=next((x for x in reversed(self.timed) if x['start']<=t),self.timed[0])
            cap=next((x for x in reversed(current['captions']) if x['start']<=t),None)
            if cap:self.graphic_text(im,cap['text'],(40,652,405,78),30,25,WHITE,2)
        return im.convert('RGB')
    def audit(self):
        a=self.times[2]
        for t in (0.,self.times[1],max(0,a-.12),a+.38,min(self.duration-.04,a+.85),self.times[3],self.times[4],self.duration-.04):
            self.frame(t)
        if self.kind=='rotation':
            need(self.geometry(a-.02)['angle']==0 and self.geometry(a+.8)['angle']==180,'Rotation réelle absente')
            need(self.geometry(a+.8)['crop']==self.geometry(a-.02)['crop'],'Le dessin a changé pendant le retournement')
        if self.kind=='panel_sequence':
            need(len({self.region(x['region']) for x in self.contract['steps']})==len(self.contract['steps']),'Cases répétées')
            for i,beat in enumerate(self.timed):
                t=min(beat['end']-.02,beat['start']+.15);self.frame(t)
                need(self.geometry(t)['index']==i,'Décalage entre case et parole')
        if self.kind=='inspection':need(self.geometry(a-.02)['crop']!=self.geometry(a+.8)['crop'],'Détail non révélé')
        if self.kind=='comparison':need(self.contract['asset']!=self.contract['second_asset'] and self.geometry(a+.7)['compare']==1,'Comparaison absente')
        return {'engine':'proof-led-scenes-v1','kind':self.kind,'action_at':a,'required':self.contract['required'],'word_nodes':0,'actual_pixel_operation':True,'panel_count':len(self.contract.get('steps',[])),'artistic_validated':False,'publication_allowed':False}
