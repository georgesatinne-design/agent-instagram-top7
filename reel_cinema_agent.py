"""New experimental autonomous factory: screenplay, semantic animation,
approved voice, actual MP4 and independent review. No old renderer imports.
"""
import argparse,json,math,subprocess,wave
from pathlib import Path
from shutil import copy2
from PIL import Image,ImageOps,ImageDraw
from reel_recovery import atomic,sha,Recovery
from reel_editorial_batch_v11 import ROOT,inventory,context
from reel_editorial_portfolio import CYCLE,classify,REJECTED
from reel_portfolio_ledger import load
from reel_cinema_writer import draft,direct,critique
from reel_cinema_canvas import Cinema,timed_graph
from reel_voice_language import tokens
from reel_director_staged import stage,obj,arr,enum,STR,compact
from reel_creative_v2 import ask
from reel_cinema_text_model import ask_text
ENGINE='cinema-semantic-v1'
ERRORS=(ValueError,RuntimeError,OSError,TypeError,KeyError,StopIteration,subprocess.SubprocessError)
def need(ok,msg):
    if not ok:raise ValueError(msg)
def read(p):return json.loads(Path(p).read_text(encoding='utf8'))
def archives(row,root):
    images={}
    for a in row['archives']:
        p=(root/a['path']).resolve()
        need(p.is_relative_to(root.resolve()) and p.is_file() and sha(p)==a['sha256'],'Archive non authentifiée')
        need(a['licence'].lower().startswith(('domaine public','public domain','cc0')),'Droits non admissibles')
        with Image.open(p) as im:images[a['id']]=ImageOps.exif_transpose(im).convert('RGB')
    return images
def regions(row,root):
    p=root/'reel_reference/creative_briefs_v2.json';result={}
    if not p.is_file():return result
    for b in read(p)['briefs']:
        if b['fact_id']!=row['id']:continue
        hashes={x['id']:x['sha256'] for x in b['assets']}
        for key,r in b['regions'].items():
            matches=[a['id'] for a in row['archives'] if a['sha256']==hashes.get(r['asset'])]
            if not matches:continue
            box=[round(x*1000) for x in r['box']]
            if not (0<=box[0]<box[2]<=1000 and 0<=box[1]<box[3]<=1000):continue
            claims=[c['text'] for c in b['claims'] if key in c['regions']]
            if claims:result[key]={'asset':matches[0],'crop':box,'rotatable':r.get('rotatable') is True,'claims':claims}
    return result
def voice(story,out):
    """Preserve Saphir's approved Estelle configuration. Never SIWIS."""
    from reel_voice_native import _take
    from reel_semantic_planner import align
    script=[{'text':b['text'],'role':'hook' if i==0 else 'story'} for i,b in enumerate(story['beats'])]
    m={'beats':script,'hook':{'spoken_prefix':' '.join(script[0]['text'].split()[:3])}}
    failures=[]
    for engine,seg in [('estelle',False),('estelle','beats'),('supertonic_F3',False),('supertonic_M1',False)]:
        folder=out/(engine+('_units' if seg else '_continuous'));folder.mkdir(parents=True,exist_ok=True)
        try:
            def generate():_take(m,{'preview_min_seconds':10},folder,segmented=seg,engine=engine)
            def check():
                a=read(folder/'voice_audit.json');need(a['coverage']>=.90 and a['voice']==engine and a['sha256']==sha(folder/'voix.wav'),'Prise insuffisante')
                with wave.open(str(folder/'voix.wav'),'rb') as w:duration=w.getnframes()/w.getframerate()
                _,coverage=align(script,a['heard'],duration,1);need(coverage>=.90,'Diction non alignée')
            Recovery(folder).run('voice',{'script':script,'engine':engine,'segments':seg,'code':sha(ROOT/'reel_voice_native.py')},['voix.wav','voice_audit.json'],[('synthèse',generate)],validate=check)
            a=read(folder/'voice_audit.json')
            with wave.open(str(folder/'voix.wav'),'rb') as w:d=w.getnframes()/w.getframerate()
            atomic(out/'voice_choice.json',{'selected':engine,'failures':failures,'human_listening_required':engine!='estelle','sha256':a['sha256']})
            return folder/'voix.wav',a,d
        except ERRORS+(ImportError,) as e:
            failures.append({'voice':engine,'reason':str(e)[:700]});atomic(out/'voice_choice.json',{'selected':None,'failures':failures})
    raise ValueError('Aucune prise française alignée')
def sound_design(audio,times,events,out):
    """Original, quiet per-event punctuation; no unlicensed music.
    The validated narration remains unchanged except for the final mix.
    """
    import numpy as np,soundfile as sf
    data,sr=sf.read(audio);need(data.ndim==1 and sr==48000,'Piste voix incompatible')
    result=data.copy();last=-10.;marks=[]
    for t,e in zip(times,events):
        if e['action'] not in ('reveal','rotate','focus','contrast') or t-last<4:continue
        dur=.13 if e['action']!='rotate' else .24
        z=np.arange(int(sr*dur))/sr
        tone=(np.sin(2*np.pi*(340*z+160*z*z))+ .35*np.sin(2*np.pi*720*z))*np.exp(-z*26)*np.minimum(1,z/.009)
        start=round(t*sr);length=min(len(tone),len(result)-start)
        if length>0:
            result[start:start+length]+=tone[:length]*.018
            marks.append({'at':t,'action':e['action'],'original':True});last=t
    sf.write(out/'mix.wav',np.clip(result,-.98,.98),sr,subtype='PCM_16')
    atomic(out/'sound_design.json',{'events':marks,'music':'none','voice_unchanged_timing':True})
    return out/'mix.wav'
def encode(cinema,voice,duration,out):
    dst=out/'film_cinema.mp4';tmp=out/'encoding.mp4'
    proc=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','540x960','-r','30','-i','pipe:0','-i',str(voice),'-map','0:v','-map','1:a','-vf','scale=1080:1920:flags=lanczos','-af','loudnorm=I=-15:TP=-1.5:LRA=9','-c:v','libx264','-preset','veryfast','-crf','19','-maxrate','18M','-bufsize','36M','-profile:v','high','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-threads','3','-pix_fmt','yuv420p','-c:a','aac','-ar','48000','-ac','2','-b:a','256k','-movflags','+faststart',str(tmp)],stdin=subprocess.PIPE)
    try:
        for i in range(math.ceil(duration*30)):proc.stdin.write(cinema.frame(i/30).tobytes())
        proc.stdin.close();need(proc.wait(timeout=180)==0,'Encodage échoué')
    finally:
        if proc.poll() is None:proc.kill();proc.wait()
    meta=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(tmp)],timeout=30))
    v=next(s for s in meta['streams'] if s['codec_type']=='video');a=next(s for s in meta['streams'] if s['codec_type']=='audio')
    need(v['width']==1080 and v['height']==1920 and v['r_frame_rate']=='30/1' and a['channels']==2 and abs(float(meta['format']['duration'])-duration)<.3,'Export invalide')
    subprocess.run(['ffmpeg','-v','error','-xerror','-i',str(tmp),'-f','null','-'],check=True,timeout=120)
    tmp.replace(dst);return dst,meta
def render(row,story,plan,images,reg,folder,shared_voice):
    from reel_manual import write_srt
    audio,a,d=voice(story,shared_voice)
    timed,times,coverage=timed_graph(story,plan,a['heard'],d)
    canvas=Cinema(story,plan,images,reg,timed,times);audit=canvas.audit()
    atomic(folder/'timeline.json',{'beats':timed,'reveals':times,'graph':plan})
    write_srt(timed,folder/'captions.srt')
    for i,t in enumerate(times):canvas.frame(min(d-.04,t+.75)).save(folder/f'scene_{i:02d}.jpg',quality=93)
    mix=sound_design(audio,times,plan['events'],folder)
    movie,meta=encode(canvas,mix,d,folder)
    copy2(audio,folder/'voice.wav')
    atomic(folder/'delivery.json',{'engine':ENGINE,'id':row['id'],'sha256':sha(movie),'duration':d,'voice':{'voice':a['voice'],'sha256':sha(audio),'coverage':coverage},'graph_audit':audit,'source_entailment_validated':False,'artistic_validated':False,'publication_allowed':False,'export':meta})
    return movie
def review(row,story,plan,folder,judge=ask):
    report=read(folder/'delivery.json');movie=folder/'film_cinema.mp4';need(sha(movie)==report['sha256'],'Film altéré')
    duration=report['duration'];grid=Image.new('RGB',(270*3,504*3),'#21172e');d=ImageDraw.Draw(grid)
    for i in range(9):
        t=min(duration-.05,i*duration/8);p=folder/f'decoded_{i:02d}.jpg'
        subprocess.run(['ffmpeg','-v','error','-y','-ss',str(t),'-i',str(movie),'-frames:v','1','-vf','scale=270:480',str(p)],check=True,timeout=30)
        with Image.open(p) as im:grid.paste(im,(i%3*270,i//3*504+24))
        d.text((i%3*270+5,i//3*504+5),f'{t:.1f} s',fill='white')
    grid.save(folder/'encoded_review.jpg',quality=90)
    schema=obj({'verdict':enum(('REVISE','REJECT','READY_FOR_HUMAN_REVIEW')),'problems':arr(STR,0,5),'reason':STR})
    def check(x):need(x['reason'].strip() and ((x['verdict']=='READY_FOR_HUMAN_REVIEW')==(not x['problems'])),'Verdict contradictoire')
    q=stage(folder/'review','decoded','Critique sévère des images réellement encodées. Refuse PowerPoint, graphisme générique, contenu qui ne raconte rien, photos décoratives, texte illisible, mauvaise hiérarchie, promesse non tenue, lien trompeur. Une construction visuelle doit faire comprendre la découverte même sans voix. Tu n’as pas entendu le son et ne peux pas certifier la qualité artistique. '+compact({'story':story,'graph':plan,'sources':row['records']}),schema,check,images=[grid],judge=judge,limit=600)
    atomic(folder/'review_receipt.json',{'sha256':sha(movie),**q,'artistic_validated':False,'publication_allowed':False})
    return q
def subject(row,root,folder,judge=ask):
    images=archives(row,root);reg=regions(row,root);folder.mkdir(parents=True,exist_ok=True)
    story=draft(row,folder/'writing',judge);atomic(folder/'story.json',story)
    plan=direct(row,story,images,reg,folder/'direction',judge);atomic(folder/'graph.json',plan)
    # Avoid a costly second rewrite of an otherwise valid working cut. Keep
    # independent factual review explicitly pending until it is actually done.
    try:
        q=critique(row,story,plan,folder/'writing',judge);atomic(folder/'editorial_critique.json',q)
        if q['problems']:
            fixed=draft(row,folder/'writing',judge,feedback='; '.join(q['problems']))
            fixed_plan=direct(row,fixed,images,reg,folder/'direction',judge,feedback='; '.join(q['problems']))
            story,plan=fixed,fixed_plan
            atomic(folder/'story.json',story);atomic(folder/'graph.json',plan)
    except ERRORS as e:atomic(folder/'editorial_repair_pending.json',{'reason':str(e),'publication_allowed':False})
    shared_voice=folder/'voice_cache';shared_voice.mkdir(exist_ok=True)
    for attempt in range(2):
        cut=folder/('cut_'+str(attempt));cut.mkdir(exist_ok=True)
        atomic(cut/'story.json',story);atomic(cut/'graph.json',plan)
        try:movie=render(row,story,plan,images,reg,cut,shared_voice)
        except ERRORS as e:
            atomic(cut/'render_error.json',{'reason':str(e)})
            if attempt:raise
            plan=direct(row,story,images,reg,folder/'render_repair',judge,feedback=str(e))
            continue
        result={'path':str(movie.relative_to(folder)),'sha256':sha(movie),'status':'UNREVIEWED_PREVIEW','publication_allowed':False}
        atomic(folder/'latest_cut.json',result)
        try:q=review(row,story,plan,cut,judge)
        except ERRORS as e:
            atomic(cut/'review_error.json',{'reason':str(e)});return result
        result['status']=q['verdict'];atomic(folder/'latest_cut.json',result)
        if q['verdict']=='READY_FOR_HUMAN_REVIEW' or attempt:return result
        try:plan=direct(row,story,images,reg,folder/'encoded_repair',judge,feedback='; '.join(q['problems']))
        except ERRORS as e:atomic(cut/'repair_error.json',{'reason':str(e)});return result
    raise ValueError('Aucun film encodé')
def choose(rows,category,excluded):
    eligible=[r for r in rows if r['status']=='QUALIFY' and classify(r)==category and r['id'] not in excluded and r['id'] not in REJECTED]
    def score(r):
        s=r['seed'];text=' '.join(str(s.get(k,'')) for k in ('fait','contexte','detail'))
        w=set(tokens(text));mechanisms={'inspiré','inspire','retourner','pseudonyme','incendie','refusé','création','inventé','transforme','influence','sauver','première','secret','change','changer','dessins','spectacles'}
        return (len(w&mechanisms)*4+min(len(w),55)/10+min(len(r['records']),3)+min(len(r['archives']),2),r['id'])
    return sorted(eligible,key=score,reverse=True)
def choose_by_editor(rows,out,judge):
    """Use a short editorial decision instead of a five-angle tournament."""
    if len(rows)<2:return rows
    items=[{'id':r['id'],'seed':r['seed'],'archives':[a['description'] for a in r['archives']]} for r in rows[:5]]
    ids=[r['id'] for r in rows[:5]]
    try:
        schema=obj({'selected':enum(ids),'reason':STR})
        def check(x):need(x['selected'] in ids and x['reason'].strip(),'Choix incomplet')
        s=stage(out,'selection','Choisis l’anecdote qui a la surprise la plus concrète, le meilleur potentiel de transmission et une démonstration visuelle authentique, pas une date ou une biographie scolaire. '+compact(items),schema,check,judge=ask_text if judge is ask else judge,limit=180)
        return sorted(rows,key=lambda r:r['id']!=s['selected'])
    except ERRORS:return rows
def run_slot(root,out,index,judge=ask):
    ledger=load(out/'portfolio_ledger.json');done={x['slot'] for x in ledger['entries']};start=0
    while all(s in done for s in range(start,start+10)):start+=10
    slots=[s for s in range(start,start+10) if s not in done]
    if index>=len(slots):return
    slot=slots[index];category=CYCLE[slot%10]
    p=out/'cinema_report.json';report=read(p) if p.is_file() else {'attempts':[],'cuts':[],'publication_allowed':False}
    excluded={x['id'] for x in ledger['entries']}|{x['id'] for x in report['attempts']}
    if any(x['slot']==slot for x in report['cuts']):return
    candidates=choose_by_editor(choose(inventory(root),category,excluded),out/('selection_'+str(slot)),judge)
    for r in candidates[:3]:
        folder=out/r['id'];entry={'id':r['id'],'slot':slot,'category':category}
        try:
            result=subject(r,root,folder,judge);entry.update(result)
        except ERRORS as e:
            if (folder/'latest_cut.json').is_file():entry.update(read(folder/'latest_cut.json'))
            else:entry.update(status='REPAIR_REQUIRED',reason=str(e)[:1400])
        report['attempts'].append(entry);atomic(p,report)
        if entry.get('path'):
            report['cuts'].append(entry.copy());atomic(p,report)
        print(json.dumps(entry,ensure_ascii=False),flush=True)
        if entry.get('path'):return
    atomic(p,report)
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=ROOT);p.add_argument('--out',type=Path,required=True);p.add_argument('--index',type=int,required=True);a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True);run_slot(a.root,a.out,a.index)
if __name__=='__main__':main()
