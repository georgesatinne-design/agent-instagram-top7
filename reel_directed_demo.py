"""Laboratoire de réalisation : une démonstration visuelle, pas un carrousel.
Les zones du document sont annotées après inspection réelle. Aucun mouvement
sans justification documentaire. Voix expressive à auditionner, pas de repli SIWIS.
"""
import argparse,hashlib,json,math,subprocess,wave
from pathlib import Path
from PIL import Image,ImageDraw,ImageOps
from reel_semantic_render import assets_for
from reel_voice_language import tokens
from reel_semantic_planner import align
from reel_voice_native import recognize
from reel_preview_export import COLOR_FILTER,export_contract
from reel_manual import need,write_srt
from reel_pilot import font,INK,CREAM,YELLOW
from reel_motion_continuous import text_layout
from difflib import SequenceMatcher

ROOT=Path(__file__).resolve().parent
FPS=30
def validate(m):
    need(m['fact_id']!='fenouillard-feuilleton','Angle rejeté par le propriétaire')
    need(len(m['hooks'])>=5 and len([h for h in m['hooks'] if h.get('selected')])==1,'Accroches insuffisantes')
    need(next(h['spoken'] for h in m['hooks'] if h.get('selected'))==m['beats'][0]['text'],'Accroche différente')
    need(m['editorial']['certainty']=='confirmed' and m['editorial']['rights_status']=='preview_only','Dossier non admissible')
    need(m['editorial']['reasons'].get('surprise') and m['editorial']['reasons'].get('share'),'Intérêt non justifié')
    need(m['beats'][0]['motion']=='flip' and sum(b['motion']=='flip' for b in m['beats'])>=2,'Démonstration visuelle absente')
    for b in m['beats']:
        need(b['region'] in m['regions'] and b['reason'] and b['proof'],'Plan non motivé')
        need(b['motion'] in ('flip','still','still_rotated','comparison'),'Technique inconnue')
        if b['motion']=='flip':need(tokens(b['action_word']) and tokens(b['action_word'])[0] in tokens(b['text']),'Mot de synchronisation absent')
    for a,b,c,d in m['regions'].values():need(0<=a<c<=1 and 0<=b<d<=1,'Zone invalide')
    if m.get('film_version'):
        from reel_film_grammar import validate_film
        validate_film(m)
    if m.get('narrative_version'):
        from reel_curiosity_contract import review
        review(m)
    return m

def crop(im,box):
    w,h=im.size
    return im.crop(tuple(round(v*(w if i%2==0 else h)) for i,v in enumerate(box)))
def put(im,art,box):
    x,y,w,h=box
    tile=ImageOps.contain(art,(w,h),Image.Resampling.LANCZOS)
    im.paste(tile,(x+(w-tile.width)//2,y+(h-tile.height)//2))
def text(im,s,y,size=64,color=CREAM,max_lines=2,width=800):
    if not s:return
    d=ImageDraw.Draw(im);f,lines=text_layout(d,s,width,size,38,max_lines)
    for i,line in enumerate(lines):
        xy=(485,y+i*round(f.size*1.1))
        bb=d.textbbox(xy,line,font=f,anchor='mm')
        need(bb[0]>=80 and bb[2]<=890 and bb[1]>=270 and bb[3]<=1250,'Texte hors zone')
        d.text(xy,line,font=f,fill=color,anchor='mm')
def rotation_progress(t,at,span=.66):
    u=max(0.,min(1.,(t-at)/span))
    return u*u*(3-2*u)
def rotate_fixed(art,degrees):
    # Constant scale; square accommodates diagonal without cropping the original.
    edge=math.ceil(math.hypot(*art.size))
    stage=Image.new('RGB',(edge,edge),INK)
    stage.paste(art,((edge-art.width)//2,(edge-art.height)//2))
    return stage.rotate(degrees,resample=Image.Resampling.BICUBIC,expand=False,fillcolor=INK)
def draw(m,shot,t,archive,*,clean=False,preview=False):
    if m.get('film_version'):
        from reel_film_grammar import draw as draw_film
        return draw_film(m,shot,t,archive,clean=clean,preview=preview)
    im=Image.new('RGB',(1080,1920),INK);d=ImageDraw.Draw(im)
    art=crop(archive,m['regions'][shot['region']])
    motion=shot['motion']
    text(im,'ANECDOTE BD · GUSTAVE VERBEEK',294,40,YELLOW,1)
    text(im,shot['headline'],362,55,CREAM,2)
    if motion=='flip':
        u=rotation_progress(t,shot['action_at'])
        # Physical rotation of the same pixels. No morphing, no invented illustration.
        put(im,rotate_fixed(art,180*u),(80,465,810,610))
    elif motion=='comparison':
        put(im,art,(80,460,385,490))
        put(im,art.transpose(Image.Transpose.ROTATE_180),(505,460,385,490))
        # Separate labels with fixed positions, no intrusion into proof.
        d.rectangle((80,950,890,1040),fill=INK)
        f=font(43)
        d.text((272,980),'À L’ENDROIT',font=f,fill=YELLOW,anchor='mm')
        d.text((697,980),'À L’ENVERS',font=f,fill=YELLOW,anchor='mm')
    else:
        if motion=='still_rotated':art=art.transpose(Image.Transpose.ROTATE_180)
        put(im,art,(80,485,810,585))
    if not clean:
        caption=next((x['text'] for x in reversed(shot.get('captions',[])) if x['start']<=t),'')
        if caption:text(im,caption,1135,58,CREAM,2)
    d.text((865,1310),'Illyadera',font=font(40,True),fill=YELLOW,anchor='rm')
    if preview:d.text((485,1460),'MAQUETTE MUETTE · TEMPS CIBLES',font=font(35),fill=CREAM,anchor='mm')
    return im

def target_shots(m):
    rows=[];t=0.
    for b in m['beats']:
        n=len(tokens(b['text']));end=t+max(2.5,n*60/155)
        row={**b,'start':t,'end':end,'captions':[]}
        if b['motion']=='flip':
            ix=tokens(b['text']).index(tokens(b['action_word'])[0]);row['action_at']=t+ix*60/155
        row['events']=[{**e,'at':t+tokens(b['text']).index(tokens(e['word'])[0])*60/155} for e in b.get('visual_events',[])]
        rows.append(row);t=end
    return rows,t
def measured_shots(m,heard,duration):
    rows,coverage=align(m['beats'],heard,duration,1)
    need(coverage>=.86,'Couverture vocale insuffisante')
    for s in rows:
        if s['motion']=='flip':need(s['start']<=s['action_at'] and s['action_at']+.66<=s['end'],'Mouvement non logeable dans la phrase')
    return rows,coverage

def encode(m,shots,archive,out,duration,audio=None,preview=False,*,preset='veryfast'):
    target=Path(out)
    timeline=None
    if m.get('film_version')=='multipiste_v2':
        from reel_multitrack import make_timeline,draw as draw_multi,frame_key,audit as audit_timeline
        timeline=make_timeline(m,shots)
        (target.parent/'timeline.json').write_text(json.dumps(timeline,ensure_ascii=False,indent=2))
        (target.parent/'creative_review.json').write_text(json.dumps(audit_timeline(timeline,shots),ensure_ascii=False,indent=2))
    args=['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','1080x1920','-r','30','-i','pipe:0']
    if audio:args+=['-i',str(audio),'-c:a','aac','-ar','48000','-ac','2','-b:a','256k']
    else:args+=['-an']
    args+=['-vf',COLOR_FILTER,'-c:v','libx264','-preset',preset,'-crf','19','-profile:v','high','-threads','2','-pix_fmt','yuv420p','-color_range','tv','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-movflags','+faststart+write_colr',str(target)]
    proc=subprocess.Popen(args,stdin=subprocess.PIPE);last=None;frame=None
    try:
        for i in range(math.ceil(duration*FPS)):
            t=i/FPS;s=next((s for s in reversed(shots) if s['start']<=t),shots[0])
            cap=next((x['text'] for x in reversed(s.get('captions',[])) if x['start']<=t),'')
            u=round(rotation_progress(t,s['action_at']),4) if s['motion']=='flip' else 0
            if timeline is not None:key=frame_key(timeline,t)
            elif m.get('film_version'):
                from reel_film_grammar import state
                key=(s['start'],cap,state(s,t))
            else:key=(s['start'],cap,u)
            if key!=last:
                frame=(draw_multi(m,timeline,t,archive,preview=preview) if timeline is not None else draw(m,s,t,archive,preview=preview)).tobytes();last=key
            proc.stdin.write(frame)
        proc.stdin.close()
        if proc.wait(timeout=120):raise RuntimeError('Encodage échoué')
    finally:
        if proc.poll() is None:proc.kill();proc.wait()
    return target

def verify_events(path,shots):
    import numpy as np
    # Crop the proof area only. Subtitle changes cannot pass this test.
    raw=subprocess.run(['ffmpeg','-v','error','-i',str(path),'-vf','crop=810:620:80:455,scale=81:62,format=gray','-f','rawvideo','pipe:1'],check=True,capture_output=True,timeout=120).stdout
    f=np.frombuffer(raw,dtype=np.uint8).reshape(-1,62,81).astype(np.int16)
    results=[]
    for s in shots:
        if s['motion']!='flip':continue
        a=max(0,round(s['action_at']*30));z=min(len(f)-1,round((s['action_at']+.66)*30))
        delta=np.abs(np.diff(f[a:z+1],axis=0)).mean(axis=(1,2))
        changed=int((delta>.5).sum());difference=float(np.abs(f[a]-f[z]).mean())
        need(changed>=8 and difference>2,'Mouvement informatif absent dans la vidéo encodée')
        results.append({'second':s['action_at'],'changed_frames':changed,'before_after_delta':difference,'reason':s['reason']})
    need(len(results)>=2,'Deux démonstrations non produites')
    return {'events':results,'technical_only':True,'artistic_validated':False,'publication_allowed':False}

def voice_audit(path,m):
    import soundfile as sf
    heard=recognize(path);duration=sf.info(str(path)).duration
    expected=tokens(' '.join(b['text'] for b in m['beats']))
    observed=tokens(' '.join(w['word'] for w in heard))
    matcher=SequenceMatcher(None,expected,observed,autojunk=False)
    coverage=sum(x.size for x in matcher.get_matching_blocks())/len(expected)
    result={'heard':heard,'coverage':coverage,'duration_s':duration,'wpm':len(expected)*60/duration,'first_words_ok':bool(heard and heard[0]['start']<=.35 and observed[:3]==expected[:3]),'perceptual_review':False,'sha256':hashlib.sha256(Path(path).read_bytes()).hexdigest()}
    return result

def audition(m,out,*,repair=False):
    import torch,soundfile as sf,numpy as np
    from qwen_tts import Qwen3TTSModel
    from reel_voice_language import spoken_dates
    torch.set_num_threads(4)
    model=Qwen3TTSModel.from_pretrained('Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign',device_map='cpu',dtype=torch.float32,attn_implementation='sdpa')
    script='\n'.join(b['text'] for b in m['beats'])
    directions=[
        ('complice','Voix française native, adulte, conversation complice entre amis. Regardez le dessin avec une curiosité réelle. Première phrase très brève, pause juste avant la découverte, étonnement souriant sur un chiot. Ensuite explique simplement, accélère légèrement le geste, laisse respirer la comparaison, chute courte avec admiration. Pas de voix publicitaire, pas de récitation, pas de monotonie. Ne prononce aucun commentaire, seulement le texte.'),
        ('documentaire','Narrateur français natif, naturel, chaleureux et passionné par le dessin. Ouverture vive et précise. Mets un contraste audible entre vieux monsieur et chiot, puis une pause courte. Contexte fluide, surprise et émerveillement sans jouer la comédie. Termine avec une cadence descendante et une conclusion nette. Uniquement les mots fournis.')]
    if m.get('narrative_version'):
        directions=[('complice','Français natif, conversation vivante, comme un ami montrant une illusion sur son téléphone. Question brève, vraie curiosité, petite respiration avant le geste. Sourire audible sur Le voilà. Relance étonnée sur toute la page, explication légère et fluide, pause pour regarder le panier, chute courte et admirative. Pas de récitation, de ton publicitaire ou de surjeu. Dis uniquement le texte.'),('documentaire','Narration française naturelle, énergique mais posée, une énigme visuelle. Distingue question, réponse, relance et découverte par les intentions et les silences. Prononce Gustave Verbeek avec soin. Termine avec une cadence nette. Uniquement le texte fourni.')]
    rows=[];accepted=[]
    # A third, differently directed take is attempted only if neither main take is usable.
    directions.append(('reprise','Voix française naturelle, récit oral, phrases courtes et pauses nettes. Articule les mots du scénario, surtout les actions et les noms propres. Question et réponse distinctes, ton vivant sans surjeu. Dis uniquement le texte.'))
    if repair:
        directions=[('reprise_segmentee',directions[-1][1]+' Garde la même personnalité et le même registre; diction française nette, sans anglicisme.'),('reprise_continue',directions[-1][1])]
    for idx,(name,direction) in enumerate(directions):
        if (idx==2 or repair) and accepted:break
        torch.manual_seed(73+idx*86)
        folder=out/name;folder.mkdir(exist_ok=True)
        try:
            from reel_recovery import Recovery,sha,atomic
            checkpoint=Recovery(folder)
            def synth():
                if name=='reprise_segmentee':
                    parts=[' '.join(b['text'] for b in m['beats'][:2]),' '.join(b['text'] for b in m['beats'][2:])]
                    segments=[];rate=None
                    for i,part in enumerate(parts):
                        torch.manual_seed(319)
                        waves,sr=model.generate_voice_design(text=spoken_dates(part),language='French',instruct=direction,max_new_tokens=2048)
                        if rate is not None and sr!=rate:raise ValueError('Cadences vocales incompatibles')
                        rate=sr;segments.append(np.asarray(waves[0],dtype=np.float32).reshape(-1))
                        sf.write(folder/f'segment_{i}.wav',segments[-1],sr)
                    sf.write(folder/'raw.wav',np.concatenate([segments[0],np.zeros(round(rate*.12),np.float32),segments[1]]),rate)
                else:
                    waves,sr=model.generate_voice_design(text=spoken_dates(script),language='French',instruct=direction,max_new_tokens=4096)
                    sf.write(folder/'raw.wav',np.asarray(waves[0],dtype=np.float32).reshape(-1),sr)
            checkpoint.run('synthesis',{'script':script,'direction':direction,'seed':73+idx*86,'model':'Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign','code':sha(Path(__file__))},['raw.wav'],[('voice_design',synth)])
            raw=folder/'raw.wav'
            target=folder/'voix.wav'
            def normalize():
                subprocess.run(['ffmpeg','-v','error','-y','-i',str(raw),'-af','highpass=f=65,loudnorm=I=-16:TP=-2:LRA=9','-ar','48000','-ac','1','-c:a','pcm_s16le',str(target)],check=True,timeout=90)
            checkpoint.run('normalization',{'raw':sha(raw),'code':sha(Path(__file__))},['voix.wav'],[('normalisation',normalize)])
            def audit_voice():
                audit=voice_audit(target,m)
                audit.update(candidate=name,engine='qwen-voice-design',direction=direction,publication_allowed=False)
                atomic(folder/'audit.json',audit)
            checkpoint.run('asr',{'voice':sha(target),'script':script,'code':sha(Path(__file__))},['audit.json'],[('reconnaissance',audit_voice)])
            audit=json.loads((folder/'audit.json').read_text())
            need(audit['first_words_ok'] and audit['coverage']>=.90,'Diction à vérifier')
            shots,coverage=measured_shots(m,audit['heard'],audit['duration_s'])
            accepted.append((target,audit,shots));rows.append({'candidate':name,'state':'A_ECOUTER','coverage':coverage,'sha256':audit['sha256']})
        except (ValueError,RuntimeError,OSError,subprocess.SubprocessError) as exc:rows.append({'candidate':name,'state':'REFUSE_TECHNIQUE','reason':str(exc)})
        (out/'casting.json').write_text(json.dumps({'candidates':rows,'perceptual_winner':None,'publication_allowed':False,'note':'SIWIS écarté par retour propriétaire. Aucun choix artistique automatique.'},ensure_ascii=False,indent=2))
    return accepted

def main():
    a=argparse.ArgumentParser();a.add_argument('--manifest',type=Path,required=True);a.add_argument('--out',type=Path,required=True);a.add_argument('--voice',action='store_true');a.add_argument('--reuse',type=Path);x=a.parse_args()
    x.out.mkdir(parents=True,exist_ok=True)
    m=validate(json.loads(x.manifest.read_text(encoding='utf8')));_,images=assets_for(m);archive=images['christmas1904']
    (x.out/'script.txt').write_text('\n'.join(b['text'] for b in m['beats']),encoding='utf8')
    shots,duration=target_shots(m)
    (x.out/'direction_target.json').write_text(json.dumps({'shots':shots,'timing':'cible','publication_allowed':False},ensure_ascii=False,indent=2))
    if m.get('film_version')=='multipiste_v2':
        from reel_multitrack import make_timeline,draw as draw_multi
        timeline=make_timeline(m,shots)
        for clip in timeline['video']:
            for sec in (clip['start'],(clip['start']+clip['end'])/2,max(clip['start'],clip['end']-.001)):
                draw_multi(m,timeline,sec,archive)
        # The first three seconds are checked at actual frame cadence, including accents.
        for i in range(min(90,math.ceil(duration*30))):draw_multi(m,timeline,i/30,archive)
    if not x.reuse and not x.voice:
        target=encode(m,shots,archive,x.out/'demonstration_muette.mp4',duration,preview=True)
        (x.out/'motion_preview.json').write_text(json.dumps(verify_events(target,shots),ensure_ascii=False,indent=2))
    if not x.voice and not x.reuse:return
    if x.reuse:
        from shutil import copy2
        expected='\n'.join(b['text'] for b in m['beats'])
        if not (x.reuse/'script.txt').is_file() or (x.reuse/'script.txt').read_text(encoding='utf8')!=expected:
            if not x.voice:raise ValueError('Scénario de la prise différent')
            x.reuse=x.out/'no_compatible_checkpoint'
        candidates=[]
        from reel_recovery import Recovery
        journal=Recovery(x.out)
        for name in ('complice','documentaire','reprise','reprise_segmentee','reprise_continue'):
            source=x.reuse/name;folder=x.out/name
            if not source.is_dir():continue
            folder.mkdir(exist_ok=True)
            try:
                audit=json.loads((source/'audit.json').read_text())
                target=folder/'voix.wav';copy2(source/'voix.wav',target)
                need(hashlib.sha256(target.read_bytes()).hexdigest()==audit['sha256'],'Voix modifiée')
                need(audit['first_words_ok'] and audit['coverage']>=.90,'Diction à vérifier')
                shots,coverage=measured_shots(m,audit['heard'],audit['duration_s'])
                from reel_cross_run import restore_verified
                restore_verified(source,folder,allowed={'mix','master'})
                candidates.append((target,audit,shots))
            except (ValueError,OSError,RuntimeError,KeyError) as exc:
                journal.event('reuse:'+name,'REFUSE',reason=str(exc))
        if not candidates and x.voice:candidates=audition(m,x.out,repair=True)
    else:candidates=audition(m,x.out)
    need(candidates,'Aucune prise admissible : essai incomplet')
    from reel_recovery import Recovery,sha,atomic
    journal=Recovery(x.out)
    finished=[]
    for target,audit,shots in candidates:
        folder=target.parent
        try:
            render_candidate(m,archive,target,audit,shots)
            finished.append(folder.name)
            journal.event('candidate:'+folder.name,'MASTER_TECHNIQUE_OK')
        except (ValueError,RuntimeError,OSError,subprocess.SubprocessError) as exc:
            journal.event('candidate:'+folder.name,'BLOQUE',reason=str(exc))
            print('CANDIDATE_BLOCKED',folder.name,str(exc))
    atomic(x.out/'delivery_status.json',{'masters':finished,'artistic_validated':False,'publication_allowed':False})
    need(finished,'Aucun master technique complet; consulter recovery.json')

def render_candidate(m,archive,target,audit,shots):
    from reel_recovery import Recovery,sha,atomic
    from reel_manual_audio import mix
    from reel_film_grammar import validate_delivery
    folder=target.parent;checkpoint=Recovery(folder)
    code={p.name:sha(p) for p in ROOT.glob('reel_*.py')}
    if m.get('film_version')=='multipiste_v2':
        from reel_creative_repair import revise
        shots,creative=revise(m,shots,archive)
        atomic(folder/'creative_experiment.json',creative)
    inputs={'voice':sha(target),'manifest':m,'shots':shots,'code':code}
    if m.get('narrative_version'):
        from reel_curiosity_contract import review
        atomic(folder/'curiosity_review.json',review(m,shots))
    audio_events=shots
    if m.get('film_version')=='multipiste_v2':
        from reel_multitrack import make_timeline
        timeline=make_timeline(m,shots)
        audio_events=[{'sound':e['kind'],'action_at':e['at']} for e in timeline['sound_events']]
        atomic(folder/'timeline_preflight.json',timeline)
    checkpoint.run('mix',{'voice':sha(target),'events':audio_events,'audio_code':code.get('reel_manual_audio.py')},
        ['mix.wav','sfx.wav','sound_design.json'],[('mix_original',lambda:mix(target,audio_events,folder))])
    mixed=folder/'mix.wav';result=folder/'reel_a_ecouter.mp4'
    def render(preset):
        temporary=folder/'render_attempt.mp4'
        encode(m,shots,archive,temporary,audit['duration_s'],mixed,preset=preset)
        # Reuse only a full, verified master. No muted or uncaptions-only fallback.
        verify_events(temporary,shots);export_contract(temporary);validate_delivery(temporary,shots)
        temporary.replace(result)
    def validate_master():
        verify_events(result,shots);export_contract(result);validate_delivery(result,shots)
    checkpoint.run('master',{'inputs':inputs,'mix':sha(mixed)},['reel_a_ecouter.mp4'],
        [('libx264_veryfast',lambda:render('veryfast')),('libx264_fast',lambda:render('fast'))],validate=validate_master)
    write_srt(shots,folder/'captions.srt')
    atomic(folder/'direction_measured.json',shots)
    atomic(folder/'render_audit.json',{'motion':verify_events(result,shots),'export':export_contract(result),'encoding':validate_delivery(result,shots),'artistic_validated':False,'publication_allowed':False,'review_status':'A_VISIONNER_AVEC_SON'})
if __name__=='__main__':main()
