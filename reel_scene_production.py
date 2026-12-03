"""The active production path. Critique rewrites the joint screenplay and staging;
it cannot merely move a text node. Retain every real encoded cut.
"""
import json,subprocess
from pathlib import Path
from shutil import copy2
from PIL import Image,ImageDraw
from reel_recovery import atomic,sha
from reel_scene_dramaturgy import qualify,write,editorial_check
from reel_scene_renderer import Film,schedule
from reel_cinema_text_model import ask_text
from reel_creative_v2 import ask
from reel_director_staged import stage,obj,arr,enum,STR,compact
from reel_manual import write_srt
ERRORS=(ValueError,RuntimeError,OSError,TypeError,KeyError,StopIteration,subprocess.SubprocessError)
def need(ok,msg):
    if not ok:raise ValueError(msg)
def read(p):return json.loads(Path(p).read_text(encoding='utf8'))
def review(movie,story,contract,times,folder,judge=ask):
    # Deliberately sample the actual action, not uniform times which can miss it.
    a=times[2];duration=read(folder/'delivery.json')['duration']
    samples=[0.,times[1]+.2,max(0,a-.15),a+.38,a+.85,max(a+.95,times[3]+.3),duration-.15]
    if contract['kind']=='panel_sequence':
        timeline=read(folder/'timeline.json')['beats'];samples=[(b['start']+b['end'])/2 for b in timeline][:8]
    grid=Image.new('RGB',(270*4,504*2),'#21172e');d=ImageDraw.Draw(grid)
    for i,t in enumerate(samples):
        t=max(0,min(duration-.06,t));p=folder/f'decoded_{i:02d}.jpg'
        subprocess.run(['ffmpeg','-v','error','-y','-ss',str(t),'-i',str(movie),'-frames:v','1','-vf','scale=270:480',str(p)],check=True,timeout=30)
        with Image.open(p) as im:grid.paste(im,(i%4*270,i//4*504+24))
        d.text((i%4*270+5,i//4*504+5),f'{t:.2f} s',fill='white')
    grid.save(folder/'encoded_review.jpg',quality=92)
    schema=obj({'issues':arr(STR,0,5),'action_visible':enum(['YES','NO','UNCLEAR']),'reason':STR})
    q=stage(folder/'review','action_frames','Observe les images du fichier encodé, avant, pendant et après l’action. La preuve reste-t-elle lisible? Le changement demandé est-il réellement visible? Peut-on comprendre le fait central par l’image et le récit? Refuse un diaporama, une preuve trop petite, une transformation absente, une accumulation de texte, une fausse relation ou une absence de découverte. Ne prétends pas avoir entendu le son. '+compact({'story':story,'contract':contract}),schema,lambda x:need(x['reason'].strip(),'Critique vide'),images=[grid],judge=judge,limit=400)
    verdict='READY_FOR_HUMAN_REVIEW' if q['action_visible']=='YES' and not q['issues'] else 'REVISE'
    result={'sha256':sha(movie),'verdict':verdict,'problems':q['issues'],'action_visible':q['action_visible'],'reason':q['reason'],'artistic_validated':False,'publication_allowed':False}
    atomic(folder/'review_receipt.json',result);return result
def subject(row,root,folder,judge=ask):
    # Import ONLY low-level reusable components: voice, image verification,
    # native encoder, sound mix. Never call old draft/direct/Cinema/graph.
    from reel_cinema_agent import archives,regions,voice,encode,sound_design
    images=archives(row,root);reg=regions(row,root);folder.mkdir(parents=True,exist_ok=True)
    textjudge=ask_text if judge is ask else judge
    contract,idea=qualify(row,reg,folder/'editor',textjudge)
    atomic(folder/'contract.json',contract)
    story=write(row,reg,contract,idea,folder/'writing',textjudge)
    try:
        q=editorial_check(row,reg,contract,story,folder/'editorial_review',textjudge)
        if q['issues']:
            fixed=write(row,reg,contract,idea,folder/'rewrite',textjudge,feedback='; '.join(q['issues']))
            fixed_review=editorial_check(row,reg,contract,fixed,folder/'editorial_review_2',textjudge)
            story,q=fixed,fixed_review
    except ERRORS as exc:
        q={'issues':['Revue ou réécriture non aboutie : '+str(exc)[:500]],'reason':'Aperçu de travail, jamais validé'}
    atomic(folder/'editorial_critique.json',q)
    # A second unresolved factual/editorial critique must not be hidden.
    # Render a working cut only, never mark it validated.
    last=None
    for attempt in range(2):
        cut=folder/('cut_'+str(attempt));cut.mkdir(exist_ok=True)
        atomic(cut/'story.json',story);atomic(cut/'contract.json',contract)
        try:
            audio,a,d=voice(story,cut/'voice_cache')
            timed,times,coverage=schedule(story,contract,a['heard'],d)
            film=Film(story,contract,images,reg,timed,times);audit=film.audit()
            atomic(cut/'timeline.json',{'beats':timed,'reveals':times,'contract':contract})
            write_srt(timed,cut/'captions.srt')
            # Punctuate only the central transformation, at its actual acoustic anchor.
            mix=sound_design(audio,[times[2]],[{'action':'rotate' if contract['kind']=='rotation' else 'reveal'}],cut)
            movie,meta=encode(film,mix,d,cut);copy2(audio,cut/'voice.wav')
            atomic(cut/'delivery.json',{'engine':'proof-led-scenes-v1','id':row['id'],'sha256':sha(movie),'duration':d,'voice':{'voice':a['voice'],'sha256':sha(audio),'coverage':coverage},'visual_audit':audit,'source_entailment_validated':False,'artistic_validated':False,'publication_allowed':False,'export':meta})
        except ERRORS as e:
            atomic(cut/'render_error.json',{'reason':str(e)})
            if attempt:
                if last:return last
                raise
            story=write(row,reg,contract,idea,folder/'acoustic_rewrite',textjudge,feedback=str(e))
            continue
        last={'path':str(movie.relative_to(folder)),'sha256':sha(movie),'status':'UNREVIEWED_PREVIEW','publication_allowed':False}
        atomic(folder/'latest_cut.json',last)
        try:r=review(movie,story,contract,times,cut,judge)
        except ERRORS as e:
            atomic(cut/'review_error.json',{'reason':str(e)});return last
        last['status']=r['verdict'] if not q['issues'] else 'REVISE'
        atomic(folder/'latest_cut.json',last)
        if last['status']=='READY_FOR_HUMAN_REVIEW' or attempt:return last
        # New narrative and shot timing, not a reworded title or moved node.
        try:
            story=write(row,reg,contract,idea,folder/'film_rewrite',textjudge,feedback='; '.join(r['problems']+q['issues']))
            q=editorial_check(row,reg,contract,story,folder/'film_rewrite_review',textjudge)
        except ERRORS as e:
            atomic(cut/'repair_error.json',{'reason':str(e)});return last
    return last
