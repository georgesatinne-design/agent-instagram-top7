"""V9 continuity director. Preserve V7, reject slide-like resets.
The semantic score is authored independently of the rendered timeline.
An anchor is a recognized word within a beat, never an estimated phrase time.
"""
import argparse,json,math,hashlib,subprocess,unicodedata
from pathlib import Path
from functools import lru_cache
from PIL import Image,ImageDraw,ImageFont,ImageOps
from reel_studio_v7 import editorial,load_archives,read,digest,need
from reel_recovery import atomic
W,H,FPS=540,960,30
P={'background':'#131e27','paper':'#f1e7d0','white':'#fff8e9','gold':'#f3c76a','blue':'#92ccd3','muted':'#889da8','ink':'#111b24','red':'#e78070'}
def norm(x):return ''.join(c for c in unicodedata.normalize('NFKD',x.lower()) if c.isalnum() and not unicodedata.combining(c))
def smooth(x):
    x=max(0,min(1,x));return x*x*(3-2*x)
def mix(a,b,u):return tuple(x+(y-x)*u for x,y in zip(a,b))
@lru_cache(maxsize=100)
def font(s,bold=True):
    return ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans'+('-Bold' if bold else '')+'.ttf',s)
def draw_text(d,t,b,s,col,bold=True):
    x,y,w,h=b
    for z in range(s,13,-1):
        f=font(z,bold);r=[];line=''
        for word in t.split():
            v=(line+' '+word).strip()
            if line and d.textlength(v,font=f)>w-6:r.append(line);line=word
            else:line=v
        r.append(line);step=int(z*1.22)
        if len(r)<=3 and len(r)*step<=h and max(d.textlength(v,font=f) for v in r)<=w-6:break
    else:raise ValueError('Texte hors composition : '+t)
    yy=y+(h-len(r)*step)/2
    for line in r:
        d.text((x+(w-d.textlength(line,font=f))/2,yy),line,font=f,fill=col);yy+=step
class Director:
    def __init__(self,assets,score,timeline,heard,dossier):
        self.assets=assets;self.score=score;self.timeline=timeline;self.heard=heard;self.dossier=dossier
        self.tracks={};self.events=[];self.last={};self.compile()
        self.background=Image.new('RGB',(W,H));d=ImageDraw.Draw(self.background)
        for y in range(H):
            d.line((0,y,W,y),fill=tuple(round(a+(b-a)*y/H) for a,b in zip((14,23,31),(26,38,44))))
        for x in range(24,W,48):d.line((x,0,x,H),fill=(28,39,47),width=1)
    def anchor(self,e):
        if e.get('initial'):
            need(e['beat']==1,'Initialisation hors ouverture');return 0.
        b=self.timeline['beats'][e['beat']-1]
        hits=[w for w in self.heard if b['start']-.03<=w['start']<b['end'] and norm(w['word'])==norm(e['word'])]
        need(len(hits)>e.get('occurrence',0),'Ancre acoustique absente : '+str(e['word']))
        return hits[e.get('occurrence',0)]['start']
    def compile(self):
        dur=self.timeline['beats'][-1]['end'];known=set()
        ordered=sorted(enumerate(self.score['events']),key=lambda x:(self.anchor(x[1]),x[0]))
        for _,e in ordered:
            t=self.anchor(e);need(e['why'].strip() and 0<=t<dur,'Evénement sans motivation')
            for b in self.timeline['beats']:
                if b['start']<=t:known.update(b['facts'])
            need(set(e['facts'])<=known,'Fait futur')
            key=e['id'];old=self.last.get(key);new={**(old or {}),**e['set']};new.setdefault('alpha',1.)
            end=min(dur,t+e.get('duration',.55))
            need(end>=t and 0<=new['alpha']<=1,'Temps ou opacité invalide')
            if old is None:old={**new,'alpha':0.}
            kind=new['kind'];need(kind in ('archive','label','link','strike','focus'),'Calque inconnu')
            if kind=='archive':
                need(new['asset'] in self.assets and set(self.dossier['assets'][new['asset']]['facts'])<=known,'Archive prématurée')
                if 'crop' in new:
                    a,b,c,d=new['crop'];need(0<=a<c<=1 and 0<=b<d<=1,'Recadrage invalide')
            if kind!='link':
                x,y,w,h=new['box'];need(w>0 and h>0 and x>=24 and y>=112 and x+w<=488 and y+h<=606,'Zone utile dépassée : '+key)
            else:
                need(new['from'] in self.last and new['to'] in self.last and e['facts'],'Lien sans objets ou preuve')
            track=self.tracks.setdefault(key,[])
            need(not track or t>=track[-1][1]-.001,'Animations concurrentes : '+key)
            track.append((t,end,old,new));self.last[key]=new
            self.events.append(dict(time=t,end=end,id=key,why=e['why'],facts=e['facts'],anchor=e.get('word'),kind=kind))
        root=self.score['persistent'];need(root in self.tracks and self.tracks[root][0][0]==0,'Preuve d’ouverture absente')
        need(all(k[3]['alpha']>=.99 for k in self.tracks[root]),'Disparition de la preuve persistante')
    def state(self,t):
        s={}
        for key,track in self.tracks.items():
            for a,b,old,new in track:
                if t<a:break
                if t>=b or a==b:s[key]=dict(new);continue
                u=smooth((t-a)/(b-a));v=dict(new);v['alpha']=old['alpha']+(new['alpha']-old['alpha'])*u
                if 'box' in v:v['box']=mix(old['box'],new['box'],u)
                if 'crop' in v:v['crop']=mix(old.get('crop',(0,0,1,1)),v['crop'],u)
                s[key]=v;break
        return s
    @lru_cache(maxsize=180)
    def tile(self,aid,crop,w,h):
        a=self.assets[aid];c=tuple(round(v*n) for v,n in zip(crop,(a.width,a.height,a.width,a.height)))
        return ImageOps.contain(a.crop(c),(w,h),Image.Resampling.LANCZOS)
    def frame(self,t,captions=True):
        s=self.state(t);im=self.background.copy().convert('RGBA')
        for key,l in sorted(s.items(),key=lambda kv:kv[1].get('z',1)):
            alpha=l['alpha'];kind=l['kind']
            if alpha<.003:continue
            ov=Image.new('RGBA',(W,H));d=ImageDraw.Draw(ov);color=P[l.get('color','white')]
            if kind=='link':
                a=s[l['from']];b=s[l['to']];alpha*=min(a['alpha'],b['alpha'])
                if alpha<.003:continue
                x,y,w,h=a['box'];xx,yy,ww,hh=b['box'];start=(x+w/2,y+h/2);end=(xx+ww/2,yy+hh/2)
                if y+h<=yy or yy+hh<=y:
                    down=yy>=y+h;start=(start[0],y+h if down else y);end=(max(xx+4,min(xx+ww-4,start[0])),yy if down else yy+hh)
                elif x+w<=xx or xx+ww<=x:
                    right=xx>=x+w;start=(x+w if right else x,start[1]);end=(xx if right else xx+ww,max(yy+4,min(yy+hh-4,start[1])))
                else:
                    start=(start[0],y+h if end[1]>start[1] else y);end=(end[0],yy if end[1]>start[1] else yy+hh)
                dest=mix(start,end,alpha);d.line((*start,*dest),fill=color,width=3)
                d.ellipse((dest[0]-3,dest[1]-3,dest[0]+3,dest[1]+3),fill=color)
            else:
                x,y,w,h=map(round,l['box']);w=max(1,w);h=max(1,h)
                if kind=='archive':
                    crop=tuple(round(v,4) for v in l.get('crop',(0,0,1,1)));tile=self.tile(l['asset'],crop,w,h)
                    px=x+(w-tile.width)//2;py=y+(h-tile.height)//2
                    d.rectangle((px-4,py-4,px+tile.width+4,py+tile.height+4),fill=P['paper']);ov.paste(tile,(px,py))
                elif kind=='label':
                    if l.get('plate'):d.rounded_rectangle((x,y,x+w,y+h),radius=10,fill=P['ink'],outline=P['muted'],width=1)
                    draw_text(d,l['text'],(x,y,w,h),l.get('size',32),color,l.get('bold',True))
                elif kind=='strike':d.line((x,y+h/2,x+w*alpha,y+h/2),fill=color,width=5)
                elif kind=='focus':d.rectangle((x,y,x+w,y+h),outline=color,width=3)
            if alpha<1:ov.putalpha(ov.getchannel('A').point(lambda v:round(v*alpha)))
            im=Image.alpha_composite(im,ov)
        if captions:
            b=next(b for b in reversed(self.timeline['beats']) if b['start']<=t)
            c=next((x for x in reversed(b['captions']) if x['start']<=t),b['captions'][0]);d=ImageDraw.Draw(im)
            d.rounded_rectangle((33,613,480,679),radius=9,fill=P['ink'])
            draw_text(d,c['text'],(38,617,437,58),23,P['white'])
        return im.convert('RGB')
    def audit(self):
        duration=self.timeline['beats'][-1]['end'];samples=[self.state(t/10) for t in range(math.ceil(duration*10))]
        root=self.score['persistent']
        return dict(persistent_proof_fraction=sum(s.get(root,{}).get('alpha',0)>.99 for s in samples)/len(samples),full_scene_resets=sum(not any(l['kind']=='archive' and l['alpha']>.5 for l in s.values()) for s in samples),word_anchored_events=sum(e['anchor'] is not None for e in self.events),events=self.events,artistic_validated=False,publication_allowed=False)
def encode(director,reference,dur,out):
    tmp=out/'encoding.mp4';target=out/'film_studio_v9.mp4'
    proc=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','540x960','-r','30','-i','pipe:0','-i',str(reference),'-map','0:v','-map','1:a','-vf','scale=1080:1920:flags=bicubic','-c:v','libx264','-preset','veryfast','-crf','19','-threads','3','-pix_fmt','yuv420p','-c:a','copy','-movflags','+faststart',str(tmp)],stdin=subprocess.PIPE)
    try:
        for i in range(math.ceil(dur*30)):proc.stdin.write(director.frame(i/30).tobytes())
        proc.stdin.close();need(proc.wait(timeout=180)==0,'Encodage échoué')
    finally:
        if proc.poll() is None:proc.kill();proc.wait()
    subprocess.run(['ffmpeg','-v','error','-xerror','-i',str(tmp),'-f','null','-'],check=True)
    tmp.replace(target);return target
def main():
    p=argparse.ArgumentParser();p.add_argument('--reference',type=Path,required=True);p.add_argument('--dossier',type=Path,required=True);p.add_argument('--score',type=Path,required=True);p.add_argument('--out',type=Path,required=True);x=p.parse_args()
    r=x.reference;o=x.out;o.mkdir(exist_ok=True,parents=True);d=read(x.dossier);editorial(d);assets,evidence=load_archives(d)
    timeline=read(r/'timeline.json');report=read(r/'delivery.json');ref=r/'film_studio_v7.mp4'
    need(digest(ref)==report['sha256'],'Master de référence altéré')
    need([b['text'] for b in d['beats']]==[b['text'] for b in timeline['beats']],'Scénario différent')
    voice=next(f for f in r.glob('voice_*/voice.wav') if digest(f)==timeline['voice']['voice_sha256'])
    a=read(voice.parent/'voice_audit.json');need(a['voice_sha256']==digest(voice),'Piste non authentifiée')
    director=Director(assets,read(x.score),timeline,a['heard'],d);audit=director.audit()
    need(audit['persistent_proof_fraction']==1 and audit['full_scene_resets']==0,'Continuité perdue')
    # Preflight intermediate states, not only scene endpoints.
    for i,b in enumerate(timeline['beats']):
        for j,q in enumerate((0,.25,.5,.75,.98)):
            director.frame(b['start']+q*(b['end']-b['start'])).save(o/f'scene_{i+1}_{j}.jpg',quality=92)
    atomic(o/'preflight.json',audit);atomic(o/'sources.json',evidence)
    target=encode(director,ref,report['duration'],o)
    from shutil import copy2
    copy2(r/'captions.srt',o/'captions.srt')
    audit.update(dict(duration=report['duration'],sha256=digest(target),source_master_sha256=report['sha256'],source_voice_sha256=digest(voice),origin=read(x.score)['origin'],exact_audio_copy=True))
    atomic(o/'delivery.json',audit)
if __name__=='__main__':main()
