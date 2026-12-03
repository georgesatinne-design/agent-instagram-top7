"""Subject-independent documentary scene director; authenticated pixels only.
A model chooses evidence, framing and operations, not a subject-specific template.
Source-space geometry is distinct from an automatically proposed framing.
"""
import json,math,subprocess
from pathlib import Path
from PIL import Image,ImageDraw,ImageOps,ImageFont
from functools import lru_cache
from reel_proof_geometry_v13 import ProofTransform
from reel_studio_spatial_v10 import choose_spatial_layout
from reel_recovery import atomic,sha,Recovery
from reel_voice_language import tokens

ENGINE='adaptive-documentary-v18'
FULL=[0,0,1000,1000]
MODES=('hold','inspect','pull','compare','reveal','focus','panel_compare','rotate')
W,H=540,960
ART=(40,231,445,543)
SINGLE=(32,220,453,546)
INK='#201633';PAPER='#fff1d2';GOLD='#f6cc58';WHITE='#fff9ed'
def need(ok,msg):
    if not ok:raise ValueError(msg)
def read(p):return json.loads(Path(p).read_text(encoding='utf8'))
def rect(value):
    need(isinstance(value,list) and len(value)==4 and all(type(x) is int for x in value),'Cadre source en millièmes')
    l,t,r,b=value
    need(0<=l<r<=1000 and 0<=t<b<=1000 and r-l>=70 and b-t>=70,'Cadrage hors source ou détail minuscule')
    return value
def contains(outer,inner):
    return outer[0]<=inner[0]<inner[2]<=outer[2] and outer[1]<=inner[1]<inner[3]<=outer[3]
def phrase(text,speech):
    t=tokens(text);s=tokens(speech)
    return bool(t) and any(s[i:i+len(t)]==t for i in range(len(s)-len(t)+1))
def allowed(beat):
    return sorted(set(beat['archives']) & set(beat['evidence_ids']))
def regions_for(h,root):
    """Reuse only existing subject-bound, hash-bound documentary annotations."""
    path=root/'reel_reference/creative_briefs_v2.json'
    if not path.is_file():return {}
    result={}
    for b in read(path)['briefs']:
        if b['fact_id']!=h['fact_id']:continue
        assets={a['id']:a['sha256'] for a in b['assets']}
        for key,r in b['regions'].items():
            matches=[a['id'] for a in h['archives'] if a['sha256']==assets.get(r['asset'])]
            if not matches:continue
            claims=[c['text'] for c in b['claims'] if key in c['regions']]
            if not claims:continue
            result[key]={'asset':matches[0],'crop':rect([round(x*1000) for x in r['box']]),'rotatable':r.get('rotatable') is True,'claims':claims,'note':r['note']}
    return result
def validate_opening(op,h):
    b=h['script']['beats'][0];a=allowed(b)
    need(op['genre'] in ('BD','MANGA','COMICS'),'Genre initial')
    need(len(op['variants'])==3 and type(op['selected']) is int and 0<=op['selected']<3,'Trois ouvertures distinctes')
    need(len({tuple(tokens(x['title'])) for x in op['variants']})==3,'Accroches visuelles répétées')
    for x in op['variants']:
        need(x['primary'] in a and 2<=len(tokens(x['title']))<=8 and phrase(x['title'],b['text']) and x['why'].strip(),'Ouverture sans preuve ou titre non prononcé')
        rect(x['crop'])
def validate_scene(x,b,regions):
    a=allowed(b)
    need(x['primary'] in a and x['mode'] in MODES,'Archive non citée dans le récit')
    crop=rect(x['crop']);target=rect(x['target']);secondary=rect(x['secondary_crop'])
    need(x['why'].strip() and x['visual_claim'].strip(),'Intention visuelle absente')
    key=tokens(x['anchor']);words=tokens(b['text'])
    need(len(key)==1 and words.count(key[0])==1,'Ancre parlée ambiguë')
    if x['label']:
        need(1<=len(tokens(x['label']))<=5 and phrase(x['label'],b['text']),'Annotation non prononcée')
        # A text reveal must not precede the end of its own spoken phrase.
        lt=tokens(x['label']);positions=[i for i in range(len(words)-len(lt)+1) if words[i:i+len(lt)]==lt]
        need(len(positions)==1 and words.index(key[0])>=positions[0]+len(lt)-1,'Annotation prématurée')
    if x['mode']=='inspect':need(crop!=target and contains(crop,target),'Inspection sans rapprochement réel')
    elif x['mode']=='pull':need(crop!=target and contains(target,crop),'Dézoom sans contexte nouveau')
    else:need(crop==target,'Cadrage non justifié par cette action')
    if x['mode'] in ('compare','reveal'):
        need(x['secondary'] in a and x['secondary']!=x['primary'],'Deux preuves distinctes requises')
    elif x['mode']=='panel_compare':
        need(x['secondary']==x['primary'] and secondary!=crop,'Deux régions distinctes de la même archive')
        r=regions.get(x['region']);need(r and r['asset']==x['primary'] and r['crop']==secondary,'Deuxième région non documentée')
        need(any(z['asset']==x['primary'] and z['crop']==crop for z in regions.values()),'Première région non documentée')
    else:need(x['secondary']=='none','Archive secondaire sans fonction')
    if x['mode']=='focus':
        r=regions.get(x['region']);need(r and r['asset']==x['primary'] and contains(crop,r['crop']) and crop!=r['crop'],'Surlignage sans détail documenté dans le cadre')
    elif x['mode']=='rotate':
        r=regions.get(x['region'])
        need(r and r['rotatable'] and r['asset']==x['primary'] and r['crop']==crop,'Rotation sans annotation documentaire')
    elif x['mode']!='panel_compare':need(x['region']=='none','Région réservée à une démonstration documentée')
def validate_plan(v,h,regions):
    validate_opening(v['opening'],h)
    beats=h['script']['beats'];scenes=v['scenes']
    need(len(scenes)==len(beats),'Partition incomplète')
    for x,b in zip(scenes,beats):validate_scene(x,b,regions)
    first=v['opening']['variants'][v['opening']['selected']]
    need(scenes[0]['primary']==first['primary'] and scenes[0]['crop']==first['crop'],'Raccord ouverture')
    # Distinct visual operations must actually be rendered, not just renamed labels.
    motions=[x for x in scenes if x['mode']!='hold']
    need(len(motions)>=2,'Réalisation statique sans transformations informatives')
    need(len({x['mode'] for x in motions})>=2 or len({(x['primary'],tuple(x['target'])) for x in motions})>=3,'Réalisation répétitive')
    need(v.get('publication_allowed') is False,'Laboratoire uniquement')
def planner(h,images,root,out,judge=None,previous=None,feedback=None,revision=0):
    from reel_director_staged import stage,obj,arr,enum,STR,compact,phase
    from reel_creative_v2 import ask
    judge=judge or ask
    regions=regions_for(h,root)
    beats=h['script']['beats']
    folder=out/('adaptive_repair_'+str(revision) if feedback else 'adaptive_direction')
    style=read(root/'reel_reference/style_calibration.json')['principles']
    policy=read(root/'reel_reference/manual_v1.json')
    owner=read(root/'reel_reference/creative_feedback.json')
    common='Microdocumentaire français du 9e art. Tu diriges des objets et archives, pas des diapositives. '+compact(style)+'\nRègles : '+compact(policy['project'])+'\nRetours : '+compact(owner.get('constraints',[]))+'\n'+phase([24,26,27,38,39,40,41,43,44,45,47,48,49,50,52,53,54,55,124,126,127,138,139,140,141,142,143,144,145])
    evidence=[{k:a.get(k,'') for k in ('id','description','relevance','author','url','role')} for a in h['archives']]
    guidance=common
    common+='\nDossier : '+compact({'script':h['script'],'archives':evidence,'sources':h['source_records']})
    def pictures(ids):
        result=[]
        for aid in ids:
            im=ImageOps.contain(images[aid],(850,850));canvas=Image.new('RGB',(im.width,im.height+30),PAPER)
            canvas.paste(im,(0,30));ImageDraw.Draw(canvas).text((8,8),aid+' — original, x/y 0..1000',fill=INK);result.append(canvas)
        return result
    box=arr({'type':'integer','minimum':0,'maximum':1000},4,4)
    first=allowed(beats[0]);need(first,'Aucune preuve visuelle citée dans le hook')
    opening_schema=obj({'genre':enum(('BD','MANGA','COMICS')),'variants':arr(obj({'title':STR,'primary':enum(first),'crop':box,'why':STR}),3,3),'selected':{'type':'integer','minimum':0,'maximum':2}})
    issues=feedback.get('defects',[]) if feedback else []
    affected={x['beat'] for x in issues}
    if previous and 0 not in affected:opening=previous['opening']
    else:
        opening=stage(folder,'opening',common+'\nPropose trois ouvertures visuelles distinctes sur les archives, genre immédiatement reconnaissable. Titre = 2 à 8 mots contigus réellement prononcés. Aucune page de titre. Coordonnées source en millièmes [gauche,haut,droite,bas]. Choisis la plus concrète. '+compact(issues),opening_schema,lambda x:validate_opening(x,h),images=pictures(first),judge=judge,limit=1100)
    chosen=opening['variants'][opening['selected']]
    scenes=[]
    for i,b in enumerate(beats):
        ids=allowed(b);need(ids,'Une unité sans archive citée nécessite une recherche')
        if previous and i not in affected and not (i==0 and 0 in affected):
            x=previous['scenes'][i];validate_scene(x,b,regions);scenes.append(x);continue
        r={k:v for k,v in regions.items() if v['asset'] in ids}
        modes=list(MODES[:5])+(['focus','panel_compare'] if r else [])+(['rotate'] if any(z['rotatable'] for z in r.values()) else [])
        schema=obj({'mode':enum(modes),'primary':enum(ids),'crop':box,'target':box,'secondary':enum(['none']+ids),'secondary_crop':box,'region':enum(['none']+list(r)),'anchor':STR,'label':STR,'why':STR,'visual_claim':STR})
        prompt=guidance+'\nUnité '+str(i)+' : '+compact(b)+'\nAccroche et chute : '+compact([beats[0]['text'],beats[-1]['text']])+'\nArchives utiles : '+compact([z for z in evidence if z['id'] in ids])+'\nSources : '+compact(h['source_records'])+'\nÉtat précédent : '+compact(scenes[-1] if scenes else chosen)+'\nRégions documentées : '+compact(r)
        prompt+='\nChoisis UNE transformation utile : hold pour observer, inspect (crop contient target), pull (target contient crop), compare (deux archives visibles ensemble), reveal (une seconde archive remplace la première au moment de la découverte), focus (surlignage d’une région documentée à l’intérieur de crop), panel_compare (deux régions documentées du même document, secondary=primary et region identifie secondary_crop), rotate (uniquement région documentée rotatable, 180 degrés). Tout autre mode garde crop=target. Secondary=none hors compare/reveal/panel_compare; region=none hors rotate/focus/panel_compare. Les crops proposés sont des cadrages, pas des preuves vérifiées. Aucun zoom arbitraire. Anchor = mot unique prononcé déclenchant la transformation. Label facultatif, vide si redondant, 1–5 mots contigus terminés avant ou sur anchor. Explique en 3–10 mots la découverte visuelle et sa justification. Ne force pas le même mode pour chaque phrase. JSON complet.'
        if i==0:prompt+='\nPremier état obligatoire : '+compact(chosen)
        if feedback:prompt+='\nDéfauts précis à corriger : '+compact([z for z in issues if z['beat']==i])+'\nDiagnostic technique : '+str(feedback.get('technical_error',''))[:700]
        def check(x):
            validate_scene(x,b,regions)
            if i==0:need(x['primary']==chosen['primary'] and x['crop']==chosen['crop'],'Premier plan différent de l’ouverture choisie')
        x=stage(folder,'scene_'+str(i),prompt,schema,check,images=pictures(ids),judge=judge,limit=1100)
        scenes.append(x)
    plan={'engine':ENGINE,'opening':opening,'scenes':scenes,'regions':regions,'publication_allowed':False,'artistic_validated':False}
    validate_plan(plan,h,regions)
    atomic(out/'visual_director.json',plan)
    return plan

@lru_cache(maxsize=32)
def font(size,bold=True):
    return ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans'+('-Bold' if bold else '')+'.ttf',size)
def text_at(im,text,box,maximum=34,minimum=26,colour=WHITE,lines=2):
    if not text:return
    d=ImageDraw.Draw(im);x,y,w,h=box
    for z in range(maximum,minimum-1,-1):
        f=font(z);rows=[];line=''
        for word in text.split():
            test=(line+' '+word).strip()
            if line and d.textlength(test,font=f)>w:rows.append(line);line=word
            else:line=test
        rows.append(line);step=round(z*1.22)
        if len(rows)<=lines and len(rows)*step<=h and max(d.textlength(a,font=f) for a in rows)<=w:
            top=y+(h-len(rows)*step)/2
            for line in rows:
                d.text((x+(w-d.textlength(line,font=f))/2,top),line,font=f,fill=colour);top+=step
            return
    raise ValueError('Texte hors zone lisible : '+text)
def title_fits(text):
    try:
        text_at(Image.new('RGBA',(W,H)),text,(40,141,405,69),29,23,WHITE,2)
        return True
    except ValueError:return False
def blend(a,b,u):return tuple(x+(y-x)*u for x,y in zip(a,b))
def smooth(u):u=max(0.,min(1.,u));return u*u*(3-2*u)
def viewport(bounds):
    x,y,r,b=bounds;return (x,y,r-x,b-y)
def source_rect(im,c):
    return tuple(round(v*n/1000) for v,n in zip(c,(im.width,im.height,im.width,im.height)))
def aspect(im,c):
    l,t,r,b=source_rect(im,c);return (r-l)/max(1,b-t)
class AdaptiveDirector:
    def __init__(self,images,plan,timed):
        self.images=images;self.plan=plan;self.timed=timed
        self.duration=timed[-1]['end'];self.events=[]
        need(len(timed)==len(plan['scenes']),'Chronologie incomplète')
        for x,b in zip(plan['scenes'],timed):
            matches=[e['at'] for e in b['events'] if e['kind']=='visual']
            need(len(matches)==1 and b['start']<=matches[0]<b['end'],'Action sans mesure acoustique')
            at=matches[0];remaining=b['end']-at
            if x['mode']!='hold':need(remaining>=.18,'Révélation trop tardive pour être lisible')
            self.events.append({'at':at,'duration':min(.75,max(.12,remaining*.55)),'mode':x['mode'],'why':x['why'],'proof':x['primary'],'secondary':x['secondary']})
    def shot(self,t):
        i=max((i for i,b in enumerate(self.timed) if b['start']<=t),default=0)
        return i,self.plan['scenes'][i],self.timed[i],self.events[i]
    def objects(self,t):
        i,x,b,e=self.shot(t);u=smooth((t-e['at'])/e['duration'])
        a=x['primary'];c=x['crop'];mode=x['mode'];box=viewport(SINGLE)
        # Keep a shared source continuous across adjacent units if the new initial
        # framing is different. Never interpolate unrelated archives.
        if i and mode in ('hold','inspect','pull') and t-b['start']<.35 and t<e['at']:
            prev=self.plan['scenes'][i-1]
            if prev['primary']==a and prev['mode'] in ('hold','inspect','pull'):
                c=blend(prev['target'],c,smooth((t-b['start'])/.35))
        if mode in ('inspect','pull'):c=blend(c,x['target'],u)
        if mode=='rotate':return [(a,c,box,180*u,1.)]
        if mode in ('compare','panel_compare'):
            other=x['secondary'];sc=x['secondary_crop']
            boxes=choose_spatial_layout([aspect(self.images[a],c),aspect(self.images[other],sc)],[1.,1.],safe=ART)
            return [(a,c,blend(box,boxes[0],u),0.,1.),(other,sc,boxes[1],0.,u)]
        if mode=='reveal':
            return [(a,c,box,0.,1-u),(x['secondary'],x['secondary_crop'],box,0.,u)]
        return [(a,c,box,0.,1.)]
    @lru_cache(maxsize=96)
    def tile(self,aid,crop,box,angle):
        im=self.images[aid];sr=source_rect(im,crop)
        transform=ProofTransform(im.size,sr,box,angle)
        tile,xy=transform.raster(im)
        return tile,xy
    def frame(self,t,captions=True):
        i,x,b,e=self.shot(t)
        im=Image.new('RGBA',(W,H),INK)
        d=ImageDraw.Draw(im);d.line((40,211,445,211),fill=GOLD,width=2)
        text_at(im,'ANECDOTE '+self.plan['opening']['genre'],(40,116,405,22),16,16,GOLD,1)
        if i==0:
            op=self.plan['opening']['variants'][self.plan['opening']['selected']]
            text_at(im,op['title'],(40,141,405,69),29,23,WHITE,2)
        elif x['label'] and t>=e['at']:
            text_at(im,x['label'],(40,141,405,69),29,23,GOLD,2)
        for aid,crop,box,angle,alpha in self.objects(t):
            if alpha<=.003:continue
            tile,xy=self.tile(aid,tuple(round(q,2) for q in crop),tuple(round(q,2) for q in box),round(angle,2))
            if alpha<.999:
                tile=tile.copy();tile.putalpha(tile.getchannel('A').point(lambda q:round(q*alpha)))
            im.alpha_composite(tile,xy)
        if x['mode']=='focus' and t>=e['at']:
            aid,crop,box,angle,alpha=self.objects(t)[0];source=self.images[aid]
            transform=ProofTransform(source.size,source_rect(source,crop),box,angle)
            region=source_rect(source,self.plan['regions'][x['region']]['crop']);transform.assert_inside(region)
            layer=Image.new('RGBA',(W,H));transform.draw_outline(layer,region,GOLD,width=3)
            u=smooth((t-e['at'])/e['duration']);layer.putalpha(layer.getchannel('A').point(lambda q:round(q*u)))
            im.alpha_composite(layer)
        if captions:
            current=next((c for c in reversed(b['captions']) if c['start']<=t),None)
            if current:text_at(im,current['text'],(40,552,405,73),29,26,WHITE,2)
        return im.convert('RGB')
    def audit(self):
        samples=0;bad=0;empty=0;areas=[]
        for j in range(math.ceil(self.duration*5)):
            t=j/5;objects=self.objects(t);area=0
            for aid,crop,box,angle,alpha in objects:
                if alpha<=.01:continue
                x,y,w,h=box
                bad+=int(x<31.9 or y<219.9 or x+w>453.1 or y+h>546.1)
                transform=ProofTransform(self.images[aid].size,source_rect(self.images[aid],crop),box,angle)
                l,top,r,bottom=transform.crop;area+=(r-l)*(bottom-top)*transform.scale**2*alpha
            empty+=int(area<=0);areas.append(area);samples+=1
        need(not bad and not empty,'Preuve hors cadre ou scène vide')
        return {'samples':samples,'out_of_bounds':bad,'empty_scenes':empty,'mean_visible_source_area_px':sum(areas)/max(1,samples),'operations':[e['mode'] for e in self.events],'events':self.events,'artistic_validated':False,'publication_allowed':False}

def prepare_voice(h,out,plan=None):
    """Automatic local voice recovery. Never SIWIS, silent or invented timings.
    Keep the accepted take for future visual revisions and log every rejection.
    """
    import wave
    from reel_voice_native import _take
    from reel_semantic_planner import align
    from reel_evidence_first import repair_anchors
    script=[{'text':b['text'],'role':b['role']} for b in h['script']['beats']]
    prefix=' '.join(script[0]['text'].split()[:3])
    manifest={'beats':script,'hook':{'spoken_prefix':prefix}}
    preview=h.get('status')=='DOCUMENTED_FIRST_CUT_ONLY'
    attempts=[('estelle',False),('supertonic_F3',False),('estelle','beats'),('supertonic_M1',False),('estelle_fr6',False)]
    report=[]
    for engine,segmented in attempts:
        folder=out/(engine+'_'+('units' if segmented else 'continuous'))
        folder.mkdir(parents=True,exist_ok=True)
        record={'engine':engine,'segmented':segmented}
        try:
            def generate():_take(manifest,{'preview_min_seconds':10 if preview else 15},folder,segmented=segmented,engine=engine)
            def validate():
                a=read(folder/'voice_audit.json');need(a['voice']==engine and a['sha256']==sha(folder/'voix.wav') and a['coverage']>=.90,'Diction insuffisante')
                with wave.open(str(folder/'voix.wav'),'rb') as w:duration=w.getnframes()/w.getframerate()
                timed,coverage=align(script,a['heard'],duration,1)
                need(coverage>=.90,'Alignement acoustique insuffisant')
                if plan is not None:
                    _,beats=repair_anchors(h,plan,a['heard'],duration)
                    align(beats,a['heard'],duration,1)
            key={'script':script,'engine':engine,'segmented':segmented,'preview':preview,'code':sha(Path(__file__).with_name('reel_voice_native.py')),'alternate':sha(Path(__file__).with_name('reel_voice_alternate.py'))}
            Recovery(folder).run('voice',key,['voix.wav','voice_audit.json'],[('synthèse française locale',generate)],validate=validate)
            voice=folder/'voix.wav';a=read(folder/'voice_audit.json')
            with wave.open(str(voice),'rb') as w:duration=w.getnframes()/w.getframerate()
            record.update(status='TECHNICALLY_ADMISSIBLE',coverage=a['coverage'],wpm=a['wpm'],duration=duration,sha256=a['sha256'])
            report.append(record);atomic(out/'voice_recovery.json',{'attempts':report,'selected':engine,'human_listening_required':True,'publication_allowed':False})
            return voice,a,duration
        except (ValueError,RuntimeError,OSError,ImportError,TypeError,KeyError,subprocess.SubprocessError) as exc:
            record.update(status='REPAIR_REQUIRED',reason=str(exc)[:900]);report.append(record)
            atomic(out/'voice_recovery.json',{'attempts':report,'selected':None,'publication_allowed':False})
    raise ValueError('Aucune prise locale alignée; '+json.dumps(report,ensure_ascii=False)[:1600])
def render(h,v,images,root,out,encode):
    from reel_semantic_planner import align
    from reel_manual import write_srt
    validate_plan(v,h,regions_for(h,root))
    voice,a,duration=prepare_voice(h,out,plan=v)
    beats=[{**b,'visual_events':[{'kind':'visual','word':x['anchor']}]} for b,x in zip(h['script']['beats'],v['scenes'])]
    try:timed,coverage=align(beats,a['heard'],duration,1)
    except ValueError:
        from reel_evidence_first import repair_anchors
        v,beats=repair_anchors(h,v,a['heard'],duration)
        timed,coverage=align(beats,a['heard'],duration,1)
        atomic(out/'visual_director.json',v)
    need(coverage>=.90,'Sous-titres ou narration insuffisamment alignés')
    director=AdaptiveDirector(images,v,timed);audit=director.audit()
    atomic(out/'timeline.json',{'beats':timed,'events':director.events,'publication_allowed':False})
    # Frame inspection before encoding includes each actual semantic event.
    for i,b in enumerate(timed):
        for j,q in enumerate((0,.25,.5,.75,.98)):
            director.frame(b['start']+q*(b['end']-b['start'])).save(out/f'scene_{i+1}_{j}.jpg',quality=93)
    for i in (0,7,15,29):director.frame(i/30).save(out/f'opening_frame_{i:02d}.jpg',quality=95)
    write_srt(timed,out/'captions.srt')
    dst,meta=encode(director,voice,duration,out)
    atomic(out/'delivery.json',{'engine':ENGINE,'fact_id':h['fact_id'],'duration':duration,'sha256':sha(dst),'export':meta,'voice':{'voice':a['voice'],'engine':a['engine'],'sha256':sha(voice),'coverage':coverage,'naturalness':'A_ECOUTER','duration_target_met':20<=duration<=60},'spatial':audit,'source_entailment_validated':False,'artistic_validated':False,'publication_allowed':False})
    return dst
def review(h,out,judge=None,revision=0):
    from reel_director_staged import stage,obj,arr,enum,STR,compact
    from reel_creative_v2 import ask
    judge=judge or ask
    report=read(out/'delivery.json');movie=out/'film_studio_v11.mp4'
    need(sha(movie)==report['sha256'],'Master altéré')
    timed=read(out/'timeline.json')['beats'];sheets=[]
    # Decode both sides of each measured action from the real encoded film.
    for base in range(0,len(timed),3):
        part=timed[base:base+3];grid=Image.new('RGB',(540*2,504*len(part)),INK);d=ImageDraw.Draw(grid)
        for j,b in enumerate(part):
            at=next(e['at'] for e in b['events'] if e['kind']=='visual')
            for k,t in enumerate((max(b['start'],at-.08),min(b['end']-.04,at+.55))):
                p=out/f'decoded_{base+j}_{k}.jpg'
                subprocess.run(['ffmpeg','-v','error','-y','-ss',str(t),'-i',str(movie),'-frames:v','1','-vf','scale=270:480',str(p)],check=True,timeout=30)
                with Image.open(p) as im:grid.paste(im,(k*540+135,j*504+24))
                d.text((k*540+16,j*504+5),f'Unité {base+j} — {t:.2f} s',fill=WHITE)
        grid.save(out/f'critique_encoded_{base}.jpg',quality=92);sheets.append(grid)
    schema=obj({'verdict':enum(('READY_FOR_HUMAN_REVIEW','REVISE','REJECT')),'defects':arr(obj({'beat':{'type':'integer','minimum':0,'maximum':len(timed)-1},'problem':STR,'repair':STR}),0,8),'reason':STR,'limits':STR})
    def check(v):
        need(v['reason'].strip() and v['limits'].strip(),'Critique sans justification')
        need((v['verdict']=='READY_FOR_HUMAN_REVIEW')==(not v['defects']),'Verdict incohérent')
        need(all(x['problem'].strip() and x['repair'].strip() for x in v['defects']),'Correction non exploitable')
    prompt='Critique SÉVÈRE de ce film encodé. Les paires montrent avant/après les actions réellement prononcées. Refuse effet PowerPoint, archives illisibles, animation gratuite, promesse non comprise, cadrage trompeur, redondance des titres, texte recouvrant la preuve, décalage visible avec récit. Donne le numéro d’unité et la correction réalisable. READY_FOR_HUMAN_REVIEW seulement sans défaut identifié; ce n’est PAS une validation artistique, la voix et le mouvement continu restent à écouter/voir. '+compact(h['script'])
    critic=stage(out/f'critique_{revision}','film',prompt,schema,check,images=sheets,judge=judge,limit=1800)
    atomic(out/'review_receipt.json',{'sha256':sha(movie),'verdict':critic['verdict'],'defects':critic['defects'],'artistic_validated':False,'publication_allowed':False})
    return critic
