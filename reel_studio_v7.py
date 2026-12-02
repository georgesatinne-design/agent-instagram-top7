"""Illyadera documentary studio. A persistent scene graph, not a slideshow.
The film is compiled from a documented editorial dossier and an independent
visual score. All archive bytes are authenticated against the existing library.
No production imports, publishing credentials or generative images.
"""
import argparse,json,math,hashlib,subprocess
from pathlib import Path
from copy import deepcopy
from functools import lru_cache
from PIL import Image,ImageDraw,ImageFont,ImageOps
from reel_voice_language import tokens
from reel_recovery import atomic
from reel_semantic_planner import align
ROOT=Path(__file__).resolve().parent
W,H,FPS=720,1280,30
PALETTE={'ink':'#151d25','muted':'#75828c','paper':'#f6efdb','white':'#fffaf0','gold':'#f2c65c','blue':'#8fc9d3','dark':'#101820'}
FAMILIES={'creation','edition','technique','pseudonyme','adaptation','innovation','reception','influence'}
KINDS={'archive','label','line','panel','focus','counter','strike'}
def need(ok,msg):
    if not ok:raise ValueError(msg)
def read(p):return json.loads(Path(p).read_text(encoding='utf8'))
def digest(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def smooth(x):
    x=max(0.,min(1.,x));return x*x*(3-2*x)
def lerp(a,b,u):return a+(b-a)*u
def valid_box(box):
    return len(box)==4 and all(isinstance(v,(int,float)) and math.isfinite(v) for v in box) and box[2]>0 and box[3]>0 and 0<=box[0]<=W and 0<=box[1]<=H and box[0]+box[2]<=W+.01 and box[1]+box[3]<=H+.01

def editorial(d):
    need(d['family'] in FAMILIES and d.get('extradiegetic') is True,'Un résumé d’intrigue ne constitue pas une anecdote')
    for k in ('question','discovery','cultural_value','share_reason'):
        need(isinstance(d.get(k),str) and d[k].strip(),'Intention éditoriale manquante : '+k)
    need(len(d['hooks'])>=5 and len({tuple(tokens(h)) for h in d['hooks']})==len(d['hooks']),'Cinq accroches distinctes')
    need(d['beats'][0]['text'] in d['hooks'],'Accroche non retenue')
    sources=d['sources'];facts=d['facts'];assets=d['assets'];seen=set();texts=set();pending=set()
    need(len(d['beats'])>=4 and d['beats'][0]['role']=='hook' and d['beats'][-1]['role']=='payoff','Promesse/chute manquante')
    need(all(f['sources'] and set(f['sources'])<=set(sources) and f['text'] for f in facts.values()),'Fait sans source')
    need(all(s.get('url','').startswith('https://') and s.get('kind') in ('institution','specialist') for s in sources.values()),'Source non admissible')
    for i,b in enumerate(d['beats']):
        claims=set(b['facts']);new=claims-seen;words=tuple(tokens(b['text']))
        need(claims and claims<=set(facts) and 4<=len(words)<=30 and words not in texts,'Unité incohérente')
        need(b['role']=='payoff' or bool(new) or b.get('proof_reward'),'Information répétée sans nouvelle preuve')
        need(not (new&set(d['reserved'])) or b['role']=='reveal','Révélation trop tôt')
        opening=set(b.get('opens',[]));closing=set(b.get('closes',[]))
        need(not opening&pending and closing<=pending,'Question incohérente')
        pending=(pending|opening)-closing;seen|=claims;texts.add(words)
        need(b['reward'] and b['focus'] and b['rhythm'] in ('rapid','medium','observation'),'Fonction narrative/visuelle manquante')
    need(not pending and set(d['required'])<=seen and set(d['reserved'])<=seen,'Promesse non résolue')
    need(35<=sum(len(t) for t in texts)<=145,'Densité totale')
    for a in assets.values():
        need(a['facts'] and set(a['facts'])<=set(facts) and a['sha256'] and a['source'] in sources,'Archive sans correspondance documentaire')
    return {'status':'PASS','family':d['family'],'claims':sorted(seen),'publication_allowed':False,'artistic_validated':False,'editorial_origin':d['origin']}

def load_archives(d):
    proof=read(ROOT/'anecdotes_state/preuves_photos'/ (d['fact_id']+'.json'))['photos']
    by={p['sha256']:p for p in proof if p.get('fact_id')==d['fact_id'] and p.get('illustration_IA') is False and p.get('pertinence')}
    needed={a['sha256'] for a in d['assets'].values()};paths={}
    for p in (ROOT/'anecdotes_state/photos_authentiques').rglob('*'):
        if p.suffix.lower() not in ('.jpg','.jpeg','.png','.webp'):continue
        h=digest(p)
        if h in needed:paths[h]=p
        if needed<=set(paths):break
    images={};evidence={}
    for key,a in d['assets'].items():
        h=a['sha256'];p=by.get(h)
        need(p is not None and h in paths,'Archive absente ou non authentifiée : '+key)
        need(p['licence'].lower().startswith(('domaine public','public domain','cc0')),'Droits insuffisants')
        need(p['url_commons']==d['sources'][a['source']]['url'],'Notice d’archive différente')
        with Image.open(paths[h]) as im:images[key]=ImageOps.exif_transpose(im).convert('RGB')
        evidence[key]={'sha256':h,'path':str(paths[h].relative_to(ROOT)),'notice':p['url_commons'],'licence':p['licence'],'size':images[key].size}
    return images,evidence

def validate_layer(layer,d,known):
    need(layer['kind'] in KINDS and valid_box(layer['box']),'Calque invalide')
    need(layer.get('why','').strip(),'Intention du mouvement absente')
    need(set(layer.get('facts',[]))<=known,'Calque révélant un fait futur')
    if layer['kind']=='archive':
        a=d['assets'][layer['asset']]
        need(set(a['facts'])<=known,'Archive prématurée')
    if layer['kind'] in ('label','counter'):
        need(layer.get('text') and len(layer['text'])<=100,'Texte excessif')
    if layer['kind'] in ('line','focus','strike'):
        need(layer.get('facts') and layer.get('why'),'Relation non documentée')
    if 'crop' in layer:
        x,y,z,w=layer['crop'];need(0<=x<z<=1 and 0<=y<w<=1,'Recadrage interdit')

def compile_score(d,timed):
    """Compile explicit layer events into an absolute continuous timeline.
    Fractional timing only schedules visual movement within a measured unit;
    word anchors use real recognition timestamps when present.
    """
    state={};tracks={};events=[];known=set();previous_focus=None
    for i,(b,t) in enumerate(zip(d['beats'],timed)):
        known.update(b['facts']);start=t['start'];end=t['end']
        need(end>start and (i==0 or abs(start-timed[i-1]['end'])<.002),'Timeline discontinue')
        marks={e['kind']:e['at'] for e in t.get('events',[])}
        changes=sorted(b['ops'],key=lambda o:(marks[o['anchor']] if o.get('anchor') else start+o.get('at',0)*(end-start)))
        for op in changes:
            key=op['id'];at=marks[op['anchor']] if op.get('anchor') else start+op.get('at',0)*(end-start)
            need(start<=at<end,'Événement hors unité')
            length=min(float(op.get('duration',.48)),end-at)
            need(length>=0,'Durée négative')
            action=op['op'];before=deepcopy(state.get(key))
            if action=='add':
                need(before is None,'Calque déjà présent')
                after=deepcopy(op['layer']);validate_layer(after,d,known)
                initial={**after,'alpha':0.0}
                if op.get('entry','slide')=='slide':
                    initial['box']=[after['box'][0],after['box'][1]+18,*after['box'][2:]]
                before=initial;state[key]=after
            elif action=='change':
                need(before is not None,'Calque absent')
                after={**before,**deepcopy(op['set'])};validate_layer(after,d,known);state[key]=after
            elif action=='remove':
                need(before is not None,'Calque absent')
                after={**before,'alpha':0.0};state.pop(key)
            else:raise ValueError('Opération inconnue')
            need(op.get('why','').strip(),'Animation gratuite')
            track=tracks.setdefault(key,[])
            need(not track or at>=track[-1]['end']-.001,'Deux animations concurrentes sur un calque')
            track.append({'start':at,'end':at+length,'before':before,'after':after,'remove':action=='remove','z':after.get('z',0)})
            events.append({'beat':i+1,'layer':key,'op':action,'at':at,'end':at+length,'why':op['why']})
        need(b['focus'] in state,'Point focal absent de la scène')
        need(any(x['kind']=='archive' for x in state.values()),'Scène sans archive authentique')
        previous_focus=b['focus']
    need(any(len(t)>1 for t in tracks.values()) and len(events)>len(timed),'Pas de composition évolutive')
    return tracks,events

def sample(track,t):
    result=None
    for k in track:
        if t<k['start']:break
        if t>=k['end'] or k['end']==k['start']:
            result=None if k['remove'] else k['after'];continue
        u=smooth((t-k['start'])/(k['end']-k['start']))
        a,b=k['before'],k['after'];result=dict(b)
        result['box']=[lerp(x,y,u) for x,y in zip(a['box'],b['box'])]
        result['alpha']=lerp(a.get('alpha',1.),b.get('alpha',1.),u)
        break
    return result

@lru_cache(maxsize=128)
def font(size,bold=True):
    path='/usr/share/fonts/truetype/dejavu/DejaVuSans'+('-Bold' if bold else '')+'.ttf'
    return ImageFont.truetype(path,int(size))
def colour(x):return PALETTE.get(x,x)
def wrap(draw,text,size,width,lines):
    for s in range(int(size),17,-2):
        f=font(s);rows=[];part=''
        for word in text.split():
            test=(part+' '+word).strip()
            if draw.textlength(test,font=f)>width and part:rows.append(part);part=word
            else:part=test
        rows.append(part)
        if len(rows)<=lines and max(draw.textlength(r,font=f) for r in rows)<=width:return f,rows
    raise ValueError('Texte illisible dans le cadre : '+text)

class Studio:
    def __init__(self,images,tracks,timed):
        self.images=images;self.tracks=tracks;self.timed=timed
        self.background=Image.new('RGB',(W,H));d=ImageDraw.Draw(self.background)
        for y in range(H):
            q=y/H;d.line((0,y,W,y),fill=(int(15+14*q),int(24+15*q),int(33+13*q)))
        # Restrained original layout texture; never an invented historical image.
        for x in range(24,W,48):d.line((x,0,x,H),fill=(26,36,45),width=1)
    @lru_cache(maxsize=100)
    def tile(self,aid,crop,w,h,mode):
        im=self.images[aid]
        if crop:
            x,y,z,t=crop;im=im.crop((round(x*im.width),round(y*im.height),round(z*im.width),round(t*im.height)))
        return ImageOps.fit(im,(w,h),Image.Resampling.LANCZOS) if mode=='cover' else ImageOps.contain(im,(w,h),Image.Resampling.LANCZOS)
    def frame(self,t,captions=True):
        im=self.background.copy().convert('RGBA')
        layers=[sample(track,t) for track in self.tracks.values()]
        for l in sorted((x for x in layers if x and x.get('alpha',1)>.001),key=lambda x:x.get('z',0)):
            x,y,w,h=[round(v) for v in l['box']];w=max(w,1);h=max(h,1)
            alpha=l.get('alpha',1);overlay=Image.new('RGBA',(W,H));draw=ImageDraw.Draw(overlay)
            k=l['kind'];c=colour(l.get('color','white'))
            if k=='archive':
                tile=self.tile(l['asset'],tuple(l.get('crop',[])),w,h,l.get('fit','contain'))
                px=x+(w-tile.width)//2;py=y+(h-tile.height)//2
                draw.rectangle((px-5,py-5,px+tile.width+5,py+tile.height+5),fill=colour('paper'))
                overlay.paste(tile,(px,py))
            elif k=='panel':draw.rounded_rectangle((x,y,x+w,y+h),radius=min(16,w//4,h//4),fill=c)
            elif k=='line':
                # Line direction is a documented relation, not inferred causality.
                draw.line((x,y,x+w,y+h),fill=c,width=6)
                draw.ellipse((x-5,y-5,x+5,y+5),fill=c);draw.ellipse((x+w-5,y+h-5,x+w+5,y+h+5),fill=c)
            elif k=='focus':draw.rounded_rectangle((x,y,x+w,y+h),radius=8,outline=c,width=5)
            elif k=='strike':draw.line((x,y+h//2,x+w,y+h//2),fill=c,width=6)
            elif k in ('label','counter'):
                f,rows=wrap(draw,l['text'],l.get('size',44),w-12,l.get('lines',3))
                step=round(f.size*1.22);yy=y+(h-step*len(rows))//2
                for text in rows:
                    xx=x+6 if l.get('align')=='left' else x+(w-draw.textlength(text,font=f))/2
                    draw.text((xx,yy),text,font=f,fill=c);yy+=step
            if alpha<1:overlay.putalpha(overlay.getchannel('A').point(lambda a:round(a*alpha)))
            im=Image.alpha_composite(im,overlay)
        if captions:
            row=next((b for b in reversed(self.timed) if b['start']<=t),self.timed[0])
            cap=next((c for c in reversed(row['captions']) if c['start']<=t),None)
            if cap:
                draw=ImageDraw.Draw(im);f,lines=wrap(draw,cap['text'],34,584,2)
                step=round(f.size*1.2);height=step*len(lines)+20
                draw.rounded_rectangle((44,818-height//2,650,818+height//2),radius=12,fill=(10,15,20,245))
                yy=818-height//2+7
                for line in lines:draw.text(((694-draw.textlength(line,font=f))/2,yy),line,font=f,fill=colour('white'));yy+=step
        return im.convert('RGB')

def make_voice(d,out):
    # Use the established free local voice; the studio does not tune its casting.
    from reel_film_v2 import voice
    beats=[]
    for b in d['beats']:
        asset=next(iter(d['assets']))
        beats.append({'role':b['role'],'text':b['text'],'purpose':b['reward'],'emotion':'naturel','reward':b['reward'],'claims':b['facts'],'shots':[{'anchor':'start','region':asset,'move':'hold','why':'Synchronisation de référence','sound':'none'}]})
    brief={'regions':{a:{'asset':a,'box':[0,0,1,1]} for a in d['assets']}}
    plan={'beats':beats,'voice_direction':d['voice_direction']}
    try:src,measured,duration,audit=voice(brief,plan,out);accepted=True
    except (ValueError,RuntimeError) as exc:
        # Private visual review is distinct from a publishable master.
        candidates=[]
        for folder in out.glob('voice_*'):
            try:
                a=read(folder/'voice_audit.json');p=folder/'voice.wav'
                if a['script']==' '.join(b['text'] for b in beats) and digest(p)==a['voice_sha256'] and a['coverage']>=.82:
                    rows,c=align(beats,a['heard'],a['duration_s'],1);candidates.append((c,p,rows,a))
            except (ValueError,KeyError,OSError):continue
        need(candidates,'Aucune voix complète alignable : '+str(exc))
        _,src,measured,audit=max(candidates,key=lambda x:x[0]);duration=audit['duration_s'];accepted=False
    timed=[]
    for b,m in zip(d['beats'],measured):
        row={**b,'start':m['start'],'end':m['end'],'captions':m['captions'],'events':[]};timed.append(row)
    # Optional exact-word events, if a score requests them. No estimated word timings.
    if any(b.get('visual_events') for b in d['beats']):
        measured,_=align(d['beats'],audit['heard'],duration,1)
        for b,m in zip(timed,measured):b['events']=m['events']
    return src,timed,duration,{'accepted':accepted,'coverage':audit['coverage'],'voice_sha256':digest(src),'naturalness':'A_ECOUTER'}

def encode(studio,voice,duration,out):
    target=out/'film_studio_v7.mp4';tmp=out/'encoding.mp4'
    cmd=['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i','pipe:0','-i',str(voice),'-vf','scale=1080:1920:flags=lanczos','-af','loudnorm=I=-15:TP=-1.5:LRA=9','-c:v','libx264','-preset','veryfast','-crf','19','-threads','2','-pix_fmt','yuv420p','-c:a','aac','-ar','48000','-ac','2','-b:a','192k','-movflags','+faststart',str(tmp)]
    proc=subprocess.Popen(cmd,stdin=subprocess.PIPE)
    try:
        for i in range(math.ceil(duration*FPS)):proc.stdin.write(studio.frame(i/FPS).tobytes())
        proc.stdin.close();need(proc.wait(timeout=180)==0,'Échec encodage')
    finally:
        if proc.poll() is None:proc.kill();proc.wait()
    meta=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(tmp)]))
    v=next(s for s in meta['streams'] if s['codec_type']=='video');a=next(s for s in meta['streams'] if s['codec_type']=='audio')
    need(v['width']==1080 and v['height']==1920 and v['r_frame_rate']=='30/1' and a['channels']==2 and abs(float(meta['format']['duration'])-duration)<.2,'Export invalide')
    tmp.replace(target);return meta

def main():
    p=argparse.ArgumentParser();p.add_argument('--dossier',type=Path,required=True);p.add_argument('--out',type=Path,required=True);x=p.parse_args()
    d=read(x.dossier);out=x.out;out.mkdir(parents=True,exist_ok=True)
    report=editorial(d);images,evidence=load_archives(d)
    atomic(out/'editorial.json',report);atomic(out/'sources.json',evidence)
    # Preflight the visual score independent of voice; timings here are only a test.
    mock=[{'start':i*6.,'end':(i+1)*6.,'events':[],'captions':[]} for i in range(len(d['beats']))]
    if not any(o.get('anchor') for b in d['beats'] for o in b['ops']):
        tracks,_=compile_score(d,mock);s=Studio(images,tracks,mock)
        for i,b in enumerate(mock):s.frame((b['start']+b['end'])/2,False).save(out/f'preflight_{i+1}.jpg',quality=90)
    voice,timed,duration,audit=make_voice(d,out)
    tracks,events=compile_score(d,timed);studio=Studio(images,tracks,timed)
    atomic(out/'timeline.json',{'beats':timed,'tracks':tracks,'events':events,'voice':audit,'publication_allowed':False})
    from reel_manual import write_srt
    write_srt(timed,out/'captions.srt')
    for i,b in enumerate(timed):studio.frame((b['start']+b['end'])/2).save(out/f'scene_{i+1}.jpg',quality=92)
    meta=encode(studio,voice,duration,out)
    atomic(out/'delivery.json',{'duration':duration,'sha256':digest(out/'film_studio_v7.mp4'),'export':meta,'voice':audit,'editorial':report,'publication_allowed':False,'artistic_validated':False})
if __name__=='__main__':main()
