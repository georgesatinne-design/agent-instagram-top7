"""End-to-end experimental batch studio. Retains the V9/V10 spatial engine.
Each subject is an independent transaction. No production publishing.
Model drafts require human documentary/artistic review; an AI critique
is not a factual certification. Never substitute an archive of another author.
"""
import argparse,json,math,subprocess,re
from pathlib import Path
from collections import Counter
from PIL import Image,ImageOps,ImageDraw
from reel_editorial_batch_v11 import ROOT,VERSION,inventory,run as write_batch,context,hash_object,sha,read,need
from reel_director_staged import stage,obj,arr,enum,STR,compact,phase
from reel_creative_v2 import ask
from reel_recovery import atomic
from reel_studio_continuity_v9 import norm
from reel_studio_spatial_v10 import SpatialDirector
from reel_studio_v7 import make_voice
from reel_voice_language import tokens
import reel_adaptive_director as adaptive

ENGINE=adaptive.ENGINE
SAFE=(28,112,488,606)
STOP={'le','la','les','un','une','des','de','du','et','en','il','elle','a','au','aux','ce','se','que','qui','dans','sur','par','pour','est','son','sa','ses','mais','ou','ne','pas'}
def load_verified(h,root):
    images={}
    for a in h['archives']:
        p=(root/a['path']).resolve()
        need(p.is_relative_to(root.resolve()) and p.is_file() and sha(p)==a['sha256'],'Archive non authentifiée '+a['id'])
        need(a['licence'].lower().startswith(('domaine public','public domain','cc0')),'Droits non admissibles')
        with Image.open(p) as im:images[a['id']]=ImageOps.exif_transpose(im).convert('RGB')
    return images

def sheet(h,images):
    items=h['archives'];w=420;hh=320
    im=Image.new('RGB',(w*2,hh*math.ceil(len(items)/2)),'#eee5d4');d=ImageDraw.Draw(im)
    for i,a in enumerate(items):
        x=(i%2)*w;y=(i//2)*hh
        tile=ImageOps.contain(images[a['id']],(w-20,hh-58));im.paste(tile,(x+(w-tile.width)//2,y+38))
        d.text((x+10,y+8),a['id']+' — '+a['author'][:34],fill='black')
    return im

OPENING_TERMS={'bd','manga','comics','bande','dessinee','dessinée','neuvieme','neuvième','art'}
def validate_opening(v,h):
    op=v['opening'];first=h['script']['beats'][0];words=set(tokens(first['text']))
    need(len(op['variants'])==3 and 0<=op['selected']<3,'Trois ouvertures à comparer')
    need(len({tuple(tokens(x['title'])) for x in op['variants']})==3,'Ouvertures identiques')
    for x in op['variants']:
        t=tokens(x['title']);nt={norm(w) for w in t}
        need(3<=len(t)<=8,'Ouverture : 3 à 8 mots lisibles')
        need(bool(nt & {'bd','manga','comics'}) or {'bande','dessinee'}<=nt or {'neuvieme','art'}<=nt,'Le contenu 9e art doit être reconnaissable immédiatement')
        need(set(t)<=words|OPENING_TERMS,'Texte initial non justifié par le hook')
        need(x['proof'] in first['archives'] and x['proof'] in first['evidence_ids'],'Ouverture sans preuve citée')
        need(x['why'].strip(),'Intention initiale absente')
    need(op['variants'][op['selected']]['proof']==v['root'],'Ouverture sans continuité de preuve')
def visual_schema(ids):
    opening=obj({'variants':arr(obj({'title':STR,'proof':enum(ids),'why':STR}),3,3),'selected':{'type':'integer','minimum':0,'maximum':2}})
    return obj({'opening':opening,'root':enum(ids),'beats':arr(obj({'proof':enum(ids),'mode':enum(('observe','compare','transfer','annotate','reveal','recap')),'label':STR,'anchor':STR,'visual_claim':STR,'relation':enum(('none','comparison','same_identity','documented_transfer')),'why':STR}),5,9)})
def validate_visual(v,h):
    validate_opening(v,h)
    beats=h['script']['beats'];ids={a['id'] for a in h['archives']}
    need(len(v['beats'])==len(beats) and v['root'] in beats[0]['archives'],'Ouverture sans preuve')
    need(v['root']==v['beats'][0]['proof'],'La preuve initiale doit être le point focal')
    for b,x in zip(beats,v['beats']):
        need(x['proof'] in ids and x['proof'] in b['archives'],'Visuel non autorisé par le scénario')
        need(x['proof'] in b['evidence_ids'],'Le récit ne cite pas cette preuve')
        key=tokens(x['anchor']);words=tokens(b['text'])
        need(len(key)==1 and words.count(key[0])==1,'Ancre de réalisation non prononcée')
        need(x['why'].strip() and x['visual_claim'].strip() and 1<=len(x['label'])<=45,'Fonction visuelle absente')
        # Only words present in the narration, no invented text assertions.
        need(set(tokens(x['label']))<=set(words),'Libellé non prononcé')
        if x['relation']!='none':
            need(x['proof']!=v['root'] and x['mode'] in ('compare','transfer','recap'),'Relation sans deux preuves distinctes')
            need(v['root'] in b['archives'] and v['root'] in b['evidence_ids'],'Relation avec une archive non citée')
        if x['relation']=='documented_transfer':need(x['mode']=='transfer','Transfert non motivé')
        if x['mode']=='transfer':need(x['relation']=='documented_transfer','Transfert sans relation documentée')
    # A director must vary information function, not just animate titles.
    need(len({x['mode'] for x in v['beats']})>=3,'Partition monotone')

def visual_plan(h,images,out,judge=ask):
    ids=sorted(images)
    p='Conçois une partition pour un microdocumentaire sur le 9e art. OUVERTURE PRIORITAIRE : propose trois titres initiaux distincts de 3 à 8 mots, contenant BD, manga, comics ou bande dessinée et des mots du hook, chacun associé à une archive citée dans le hook. Dès la première image le spectateur doit identifier le genre documentaire 9e art, avant même la curiosité. Choisis celui dont le sujet et l’enjeu se comprennent sans le son; aucun générique, noir, logo, fondu d’attente, titre isolé. Le visuel, le texte et la voix sont complémentaires. La preuve reste dans la scène et se raccorde au récit. Les archives portent les identifiants visibles sur la planche contact. Aucun fait nouveau, aucune déformation, aucune image de substitution. Distingue une preuve exacte d’une illustration de contexte. Le document racine reste visible comme fil conducteur, sans être présenté comme la preuve d’une autre affirmation. Chaque transformation doit expliquer une découverte. Les labels sont des mots réellement prononcés; pas de titre par phrase. Les relations ne sont permises que si les deux preuves sont pertinentes. Ne pas inventer de lien causal.\n'+phase([124,126,127,138,139,140,141,143])+'\nDossier : '+compact({'script':h['script'],'archives':[{k:a[k] for k in ('id','description','relevance','author','url')} for a in h['archives']],'sources':h['source_records']})
    return stage(out,'visual_director',p,visual_schema(ids),lambda v:validate_visual(v,h),images=[sheet(h,images)],judge=judge,limit=1800)

def dossier(h,v):
    """Adapt editorial handoff to the established speech alignment interface.
    The visual compiler consumes evidence IDs, not generated fictitious regions.
    """
    assets={a['id']:{'facts':[a['id']],'sha256':a['sha256']} for a in h['archives']}
    beats=[]
    for b,x in zip(h['script']['beats'],v['beats']):
        beats.append({'role':b['role'],'text':b['text'],'facts':b['evidence_ids'],'reward':b['reward'],'focus':x['proof'],'rhythm':'observation' if x['mode']=='observe' else 'medium'})
    return {'fact_id':h['fact_id'],'assets':assets,'beats':beats,'voice_direction':'Français natif, naturel, complice, clair, curiosité et rythme conversationnel sans surjeu.'}

def align_anchor(word,b,heard):
    exact=[w for w in heard if b['start']<=w['start']<b['end'] and norm(w['word'])==norm(word)]
    need(len(exact)==1,'Ancre acoustique non unique ou absente : '+word)
    return exact[0]['word']

def compile_events(h,v,timed,heard):
    """Semantic states -> V9 object tracks. Persistent root; no slide-per-beat.
    This first compiler deliberately uses only full authenticated archives;
    cropped regions require separate pixel-level annotation/verification.
    """
    root=v['root'];events=[];active=None;label=None;relations=None
    root_full=[50,112,412,386];root_small=[34,125,218,349];other_box=[266,125,218,349]
    def event(i,key,fields,why,claims,anchor=None,initial=False,duration=.35):
        e={'beat':i+1,'id':key,'set':fields,'why':why,'facts':claims,'duration':duration}
        if initial:e['initial']=True;e['duration']=0
        else:e['word']=anchor
        events.append(e)
    first=h['script']['beats'][0]['evidence_ids']
    need(root in first,'Preuve initiale non citée')
    opening=v['opening']['variants'][v['opening']['selected']]
    event(0,'proof_root',{'kind':'archive','asset':root,'box':root_full,'alpha':1.,'z':2},'Fil documentaire visible dès la première image',[root],initial=True)
    label=('opening_label',opening['title'])
    event(0,label[0],{'kind':'label','text':label[1],'box':[34,508,450,86],'size':36,'color':'gold','alpha':1.,'z':5},opening['why'],first,initial=True)
    for i,(b,x,t) in enumerate(zip(h['script']['beats'],v['beats'],timed)):
        anchor=align_anchor(x['anchor'],t,heard);claims=b['evidence_ids']
        # The root remains a contextual document, not a second attribution.
        pair=x['proof']!=root
        event(i,'proof_root',{'box':root_small if pair else root_full},'Adapter la place de la preuve persistante',[root],anchor=anchor)
        if active and active!=x['proof']:
            event(i,'proof_'+active,{'alpha':0.},'Retirer la preuve dont la fonction est terminée',[],anchor=anchor,duration=.22)
        if pair and active!=x['proof']:
            event(i,'proof_'+x['proof'],{'kind':'archive','asset':x['proof'],'box':other_box,'alpha':1.,'z':2},x['why'],[x['proof']],anchor=anchor)
        if relations:
            event(i,relations,{'alpha':0.},'Fin de la relation documentée',[],anchor=anchor,duration=.2);relations=None
        if x['relation']!='none':
            relations='relation_'+str(i)
            event(i,relations,{'kind':'link','from':'proof_root','to':'proof_'+x['proof'],'color':'gold','alpha':1.,'z':4},x['visual_claim'],[root,x['proof']],anchor=anchor,duration=.5)
        active=x['proof'] if pair else None
        # Identical labels persist; the image does not restart when a sentence ends.
        if i==0:continue # L’identification initiale reste lisible jusqu’au raccord narratif suivant.
        if label and label[1]!=x['label']:
            event(i,label[0],{'alpha':0.},'Retirer une annotation terminée',[],anchor=anchor,duration=.18);label=None
        if label is None:
            label=('annotation_'+str(i),x['label'])
            event(i,label[0],{'kind':'label','text':x['label'],'box':[34,508,450,86],'size':36,'color':'gold','alpha':1.,'z':5},x['visual_claim'],claims,anchor=anchor)
    return {'persistent':'proof_root','events':events,'origin':'autonomous semantic director; full archive only'}

def encode(director,voice,duration,out):
    dst=out/'film_studio_v11.mp4';tmp=out/'encoding.mp4'
    proc=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','540x960','-r','30','-i','pipe:0','-i',str(voice),'-map','0:v','-map','1:a','-vf','scale=1080:1920:flags=lanczos','-af','loudnorm=I=-15:TP=-1.5:LRA=9','-c:v','libx264','-preset','veryfast','-crf','19','-maxrate','18M','-bufsize','36M','-profile:v','high','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-threads','3','-pix_fmt','yuv420p','-c:a','aac','-ar','48000','-ac','2','-b:a','256k','-movflags','+faststart',str(tmp)],stdin=subprocess.PIPE)
    try:
        for i in range(math.ceil(duration*30)):proc.stdin.write(director.frame(i/30).tobytes())
        proc.stdin.close();need(proc.wait(timeout=180)==0,'Encodage échoué')
    finally:
        if proc.poll() is None:proc.kill();proc.wait()
    meta=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(tmp)]))
    v=next(s for s in meta['streams'] if s['codec_type']=='video');a=next(s for s in meta['streams'] if s['codec_type']=='audio')
    need(v['width']==1080 and v['height']==1920 and v['r_frame_rate']=='30/1' and a['channels']==2 and abs(float(meta['format']['duration'])-duration)<.3,'Export invalide')
    subprocess.run(['ffmpeg','-v','error','-xerror','-i',str(tmp),'-f','null','-'],check=True,timeout=120)
    tmp.replace(dst);return dst,meta

def render(h,v,root,out):
    images=load_verified(h,root);d=dossier(h,v)
    voice,timed,duration,audit=make_voice(d,out)
    a=read(voice.parent/'voice_audit.json');need(a['voice_sha256']==sha(voice),'Piste non authentifiée')
    need(a['heard'] and a['heard'][0]['start']<=.35,'Ouverture vocale tardive')
    score=compile_events(h,v,timed,a['heard']);atomic(out/'continuity_score.json',score)
    director=SpatialDirector(images,score,{'beats':timed},a['heard'],d)
    continuity=director.audit();spatial=director.spatial_audit()
    need(continuity['persistent_proof_fraction']==1 and continuity['full_scene_resets']==0 and spatial['out_of_safe_area']==0,'Non-régression spatiale échouée')
    # Inspect the exact first 30 frames, then sample the rest of the hook.
    chosen=v['opening']['variants'][v['opening']['selected']]
    for frame in range(30):
        t=frame/30;state=director.state(t)
        need(state['proof_root']['alpha']>=.99 and state['opening_label']['alpha']>=.99,'Identification initiale interrompue')
        need(state['opening_label']['text']==chosen['title'],'Titre initial altéré')
        if frame in (0,7,15,29):director.frame(t).save(out/f'opening_frame_{frame:02d}.jpg',quality=95)
    atomic(out/'opening_audit.json',{'title':chosen['title'],'proof':chosen['proof'],'first_30_frames_present':True,'voice_start':a['heard'][0]['start'],'recognition_by_viewers':'UNTESTED','artistic_validated':False,'publication_allowed':False})
    atomic(out/'preflight.json',{'continuity':continuity,'spatial':spatial,'voice':audit})
    for i,b in enumerate(timed):
        for j,q in enumerate((0,.25,.5,.75,.98)):director.frame(b['start']+q*(b['end']-b['start'])).save(out/f'scene_{i+1}_{j}.jpg',quality=90)
    from reel_manual import write_srt
    write_srt(timed,out/'captions.srt')
    dst,meta=encode(director,voice,duration,out)
    atomic(out/'delivery.json',{'engine':ENGINE,'fact_id':h['fact_id'],'duration':duration,'sha256':sha(dst),'export':meta,'voice':audit,'continuity':continuity,'spatial':spatial,'source_entailment_validated':False,'artistic_validated':False,'publication_allowed':False})
    return dst

def review_encoded(h,out,judge=ask):
    """Review pixels decoded from the finished movie, not only planned states."""
    report=read(out/'delivery.json');movie=out/'film_studio_v11.mp4';need(sha(movie)==report['sha256'],'Film altéré')
    duration=report['duration'];tiles=[]
    for i in range(12):
        t=min(duration-.1,duration*i/12)
        p=out/f'decoded_{i:02d}.jpg'
        subprocess.run(['ffmpeg','-v','error','-y','-ss',str(t),'-i',str(movie),'-frames:v','1','-vf','scale=270:480',str(p)],check=True)
        with Image.open(p) as im:tiles.append(im.copy())
    grid=Image.new('RGB',(270*4,506*3),'#181818');d=ImageDraw.Draw(grid)
    for i,tile in enumerate(tiles):
        x=i%4*270;y=i//4*506;grid.paste(tile,(x,y+26));d.text((x+8,y+5),f'{duration*i/12:.1f} s',fill='white')
    grid.save(out/'decoded_review.jpg',quality=90)
    schema=obj({'verdict':enum(('REVIEW_REQUIRED','REVISE','REJECT')),'defects':arr(obj({'frame':{'type':'integer','minimum':0,'maximum':11},'problem':STR,'repair':STR}),0,12),'strengths':STR,'limits':STR})
    def check(v):
        need(v['limits'].strip() and v['strengths'].strip(),'Critique incomplète')
        if v['verdict'] in ('REVISE','REJECT'):need(v['defects'],'Défaut sans diagnostic')
    return stage(out,'film_critic','Critique les pixels réellement décodés de ce microdocumentaire. Recherche un effet PowerPoint, des archives trop petites, des rapprochements trompeurs, des zones vides et une mauvaise hiérarchie. Les douze images ne prouvent ni le rythme continu ni la synchronisation du son; indique ces limites. Aucun verdict ne permet de publier.\n'+compact(h['script']),schema,check,images=[grid],judge=judge,limit=1100)

def execute(root,out,mode,limit,render_limit):
    """Resume useful stages without spending a rendering slot on failed inputs.
    Audit elapsed time and keep independent subject transactions."""
    import time
    out.mkdir(parents=True,exist_ok=True)
    if mode=='write':write_batch(root,out,limit);return
    rows=inventory(root);by={r['id']:r for r in rows};report=[]
    code_identity={name:sha(Path(__file__).with_name(name)) for name in ('reel_studio_batch_v11.py','reel_studio_continuity_v9.py','reel_studio_spatial_v10.py','reel_studio_v7.py','reel_film_v2.py','reel_adaptive_director.py','reel_proof_geometry_v13.py','reel_voice_native.py','reel_lab_supply.py')}
    candidates=[]
    portfolio=read(out/'portfolio_plan.json') if (out/'portfolio_plan.json').is_file() else {'slots':[]}
    order={x['id']:x['slot'] for x in portfolio['slots'] if x.get('id')}
    for p in sorted(out.glob('*/handoff.json'),key=lambda p:(order.get(p.parent.name,999999),p.parent.name)):
        h=read(p);row=by.get(h['fact_id'])
        if h['status']!='DRAFT_REQUIRES_SOURCE_AND_ART_REVIEW' or not row or h['evidence_fingerprint']!=hash_object(context(row)):continue
        if order and h['fact_id'] not in order:continue
        candidates.append((p.parent,h))
    completed=0
    for folder,h in candidates:
        if completed>=render_limit:break
        started=time.monotonic();entry={'id':h['fact_id'],'stage':mode}
        try:
            if mode=='direct':
                adaptive.planner(h,load_verified(h,root),root,folder)
                completed+=1
                entry['status']='COMPLETED_PREVIEW_ONLY'
            elif mode=='render':
                if not (folder/'visual_director.json').is_file():
                    entry['status']='BLOCKED_NO_VISUAL_PLAN';continue
                v=read(folder/'visual_director.json');adaptive.validate_plan(v,h,adaptive.regions_for(h,root))
                identity=hash_object({'handoff':h,'visual_plan':v,'code':code_identity})
                movie=folder/'film_studio_v11.mp4';receipt=folder/'render_receipt.json'
                if receipt.is_file() and movie.is_file() and (folder/'delivery.json').is_file():
                    old=read(receipt);delivery=read(folder/'delivery.json')
                    if old.get('identity')==identity and old.get('sha256')==sha(movie)==delivery.get('sha256') and delivery.get('publication_allowed') is False:
                        entry['status']='REUSED_VERIFIED_PREVIEW';continue
                dst=adaptive.render(h,v,load_verified(h,root),root,folder,encode)
                atomic(receipt,{'identity':identity,'sha256':sha(dst),'publication_allowed':False})
                completed+=1;entry['status']='COMPLETED_PREVIEW_ONLY'
            elif mode=='review':
                if not (folder/'film_studio_v11.mp4').is_file():
                    entry['status']='BLOCKED_NO_FILM';continue
                critique=adaptive.review(h,folder)
                if critique['verdict']=='REVISE':
                    from shutil import copy2
                    rejected=folder/'rejected_first_cut';rejected.mkdir(exist_ok=True)
                    for name in ('film_studio_v11.mp4','delivery.json','visual_director.json','review_receipt.json','render_receipt.json'):
                        if (folder/name).is_file():copy2(folder/name,rejected/name)
                    images=load_verified(h,root);previous=read(folder/'visual_director.json')
                    v=adaptive.planner(h,images,root,folder,previous=previous,feedback=critique)
                    dst=adaptive.render(h,v,images,root,folder,encode)
                    identity=hash_object({'handoff':h,'visual_plan':v,'code':code_identity})
                    atomic(folder/'render_receipt.json',{'identity':identity,'sha256':sha(dst),'publication_allowed':False})
                    critique=adaptive.review(h,folder,revision=1)
                entry['critique']=critique['verdict']
                if critique['verdict']!='READY_FOR_HUMAN_REVIEW':
                    entry['status']='REJECTED_BY_CRITIC';continue
                completed+=1;entry['status']='READY_FOR_HUMAN_REVIEW'
        except (ValueError,RuntimeError,OSError,KeyError,TypeError,StopIteration,subprocess.SubprocessError) as e:
            entry.update(status='BLOCKED',reason=str(e)[:800])
        finally:
            entry['elapsed_seconds']=round(time.monotonic()-started,3)
            report.append(entry)
            atomic(out/(mode+'_report.json'),{'results':report,'completed_this_run':completed,'publication_allowed':False})
    atomic(out/(mode+'_report.json'),{'results':report,'completed_this_run':completed,'publication_allowed':False})
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=ROOT);p.add_argument('--out',type=Path,required=True);p.add_argument('--mode',choices=('write','direct','render','review'),required=True);p.add_argument('--limit',type=int,default=3);p.add_argument('--render-limit',type=int,default=1);x=p.parse_args()
    need(1<=x.limit<=20 and 1<=x.render_limit<=x.limit,'Taille de lot invalide')
    execute(x.root,x.out,x.mode,x.limit,x.render_limit)
if __name__=='__main__':main()
