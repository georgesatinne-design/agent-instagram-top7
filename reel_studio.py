"""Studio vidéo vertical natif : archives vérifiées, animation 2D et voix française.
Aucune illustration synthétique, aucune vidéo empruntée, aucun service payant.
"""
from __future__ import annotations
import array,hashlib,json,math,re,subprocess,tempfile,wave
from pathlib import Path
from PIL import Image,ImageDraw,ImageOps,ImageFont
from functools import lru_cache

FPS=30
STUDIO_VERSION='STUDIO_MOTION_V9_1'
W,H=720,1280
NIGHT='#30143F';YELLOW='#FFDE32';CREAM='#FFF8EE'
# Extraction de la région photographique seule sur une page déjà validée.
# Solution de repli, si l'original dont le hash est vérifié n'est plus en cache.
CROPS={1:(12,300,1068,650),2:(610,225,1034,550),3:(65,215,1015,710),
       4:(70,230,1010,680),5:(570,260,1008,535)}

@lru_cache(maxsize=32)
def face(size,kind='bold'):
    root=Path('/usr/share/fonts/truetype/dejavu')
    name={'bold':'DejaVuSans-Bold.ttf','regular':'DejaVuSans.ttf','script':'DejaVuSerif-Italic.ttf'}[kind]
    return ImageFont.truetype(str(root/name),size)

def load_archives(files,fact,root):
    state=Path(root)/'anecdotes_state'
    data=json.loads((state/'preuves_photos'/(fact['id']+'.json')).read_text(encoding='utf8'))
    date=Path(files[0]).parent.parent.name
    audit=json.loads((state/'audit_compositions'/(date+'_'+fact['id']+'.json')).read_text(encoding='utf8'))
    if audit.get('fact_id')!=fact['id']:raise ValueError('Audit de composition incohérent')
    verified={p['page']:p for p in audit['pages'] if p.get('type_page')=='photographie_reelle_unique' and p.get('image_source_sha256')}
    wanted={p.get('sha256') for p in data['photos'] if p.get('sha256')}
    cache={}
    for folder in (state/'photos_authentiques',state/'images_recherche_v7'):
        for p in folder.rglob('*.jpg'):
            try:
                digest=hashlib.sha256(p.read_bytes()).hexdigest()
                if digest in wanted:cache[digest]=p
            except OSError:continue
    archives={}
    for p in data['photos']:
        page=p.get('page');a=verified.get(page,{})
        if p.get('fact_id')!=fact['id'] or p.get('illustration_IA') is not False or not p.get('pertinence'):continue
        if not a or a.get('titre_commons')!=p.get('titre_commons'):continue
        # Ne pas sélectionner des médias qui imposent un crédit absent de la vidéo.
        if not str(p.get('licence','')).lower().startswith(('domaine public','public domain','cc0')):continue
        if p.get('sha256') in cache:
            with Image.open(cache[p['sha256']]) as im:art=ImageOps.exif_transpose(im).convert('RGB')
            method='original_cache_sha256'
        else:
            with Image.open(files[page-1]) as im:art=im.convert('RGB').crop(CROPS[page])
            method='zone_photo_page_verifiee'
        if min(art.size)<160:continue
        art.thumbnail((1400,1400),Image.Resampling.LANCZOS)
        archives[page]=(art,{'page':page,'role':p.get('role'),'notice':p.get('url_commons'),'sha256':p['sha256'],'method':method,'title':p.get('titre_commons'),'pertinence':p.get('pertinence')})
    if len(archives)<3 or 1 not in archives:raise RuntimeError('Trois archives authentiques distinctes, dont ouverture, requises')
    return archives

def phrase_groups(text,max_words=8):
    """Unités de souffle, ponctuation préservée; aucun mot perdu."""
    words=text.split();out=[];current=[]
    for word in words:
        current.append(word)
        if len(current)>=max_words or (len(current)>=4 and word.endswith((',', ';', ':', '.', '?', '!'))):
            out.append(' '.join(current));current=[]
    if current:
        if len(current)<=2 and out and len(out[-1].split())+len(current)<=max_words+2:out[-1]+=' '+' '.join(current)
        else:out.append(' '.join(current))
    return out

def script_beats(lines,archives,profile='A',universe='BD'):
    if len(lines)!=5:raise ValueError('Cinq étapes narratives requises')
    from reel_editorial import phrase_units
    beats=[]
    for scene,line in enumerate(lines,1):
        # Un plan par unité de voix; les photos documentent leur étape ou
        # restent explicitement des archives du sujet, sans créer de scène fictive.
        page=scene if scene in archives else (1 if scene==2 else max(k for k in archives if k<=5))
        extras=[k for k,(_,p) in archives.items() if k>5 and p['page']==scene]
        for j,group in enumerate(phrase_units(line,6 if profile=='B' else 8)):
            chosen=extras.pop(0) if extras and (j>0 or scene not in archives) else page
            beats.append({'scene':scene,'page':chosen,'text':group,'shot':len(beats),'variant':(scene+j-1)%3,'universe':universe})
    if len(beats)<6:raise ValueError('Récit trop court pour un montage dynamique')
    return beats

def ease(t):return t*t*(3-2*t)
def cover(im,size,zoom=1.,cx=.5,cy=.5):
    w,h=size;factor=max(w/im.width,h/im.height)*zoom
    resized=im.resize((max(w,round(im.width*factor)),max(h,round(im.height*factor))),Image.Resampling.BILINEAR)
    x=round((resized.width-w)*cx);y=round((resized.height-h)*cy)
    return resized.crop((x,y,x+w,y+h))

def wrap(d,txt,font,width):
    result=[];line=''
    for word in txt.split():
        trial=(line+' '+word).strip()
        if d.textlength(trial,font=font)<=width:line=trial
        else:
            if line:result.append(line)
            line=word
    if line:result.append(line)
    return result

def caption_layer(d,text,progress,y=920,active=None):
    # Chaque unité est calée sur son propre segment audio; accent de groupe,
    # pas de prétention à un alignement phonème par phonème.
    for size in range(48,31,-2):
        f=face(size);lines=wrap(d,text,f,560)
        if len(lines)<=3 and all(d.textlength(x,font=f)<=560 for x in lines):break
    else:raise ValueError('Sous-titre hors gabarit')
    h=round(size*1.17);top=y-(len(lines)*h)//2
    d.rounded_rectangle((36,top-18,650,top+len(lines)*h+18),radius=22,fill=NIGHT)
    word_index=0
    for i,line in enumerate(lines):
        words=line.split();width=d.textlength(line,font=f);x=343-width/2
        for word in words:
            # Couleur d'accent sur le mot-clef le plus long du groupe.
            accent=word_index==active
            d.text((round(x),top+i*h),word,font=f,fill=YELLOW if accent else CREAM,anchor='lt')
            x+=d.textlength(word+' ',font=f)
            word_index+=1

def genre_motion(im,genre,progress,scene,variant):
    """Ornements vectoriels, jamais de personnages ou de scènes inventés.
    Trois grammaires visuelles distinctes, même signature Illyadera."""
    d=ImageDraw.Draw(im)
    t=ease(max(0.,min(1.,progress)))
    if genre=='MANGA':
        # Lignes de vitesse uniquement dans les marges, balayage vertical.
        for i in range(7):
            y=195+i*87
            offset=round(14*t)
            d.line((0,y,18+offset,y+28),fill=CREAM,width=2)
            d.line((700-offset,y+25,719,y),fill=YELLOW,width=2)
        d.rectangle((15,195,20,815),fill=CREAM)
    elif genre=='COMICS':
        # Trame de points dans les marges et filet de case en diagonale.
        for i in range(4):
            for j in range(8):
                x=8+i*7;y=190+j*18+round(8*t)
                d.ellipse((x,y,x+3,y+3),fill=YELLOW)
        for i in range(4):
            d.line((690,200+i*45,719,178+i*45),fill=CREAM,width=3)
    else:
        # Gouttière de planche, deux filets qui dessinent le cadre.
        length=round(110+120*t)
        d.line((15,195,15,195+length),fill=YELLOW,width=4)
        d.line((15,195,45,195),fill=YELLOW,width=4)
        d.line((695,815,695,815-length),fill=CREAM,width=4)
    return im

def frame(beat,art,local,total,global_progress):
    t=min(1.,local/max(1,total-1));e=ease(t);scene=beat['scene'];v=beat['variant']
    from reel_motion import layered_scene
    im=layered_scene(art,t,v,beat.get('universe','BD'))
    genre_motion(im,beat.get('universe','BD'),t,scene,v)
    d=ImageDraw.Draw(im)
    # Transition graphique façon cases de BD : mouvement bref, pas de flash.
    if local<6:
        width=round(105*(1-ease(local/6)))
        d.polygon(((0,112),(width,112),(0,900)),fill=YELLOW)
    # Filet oblique de signature en marge, jamais sur le sous-titre.
    d.polygon(((680,730),(720,695),(720,890),(680,915)),fill=YELLOW)
    d.rectangle((0,0,W,112),fill=NIGHT)
    d.text((36,60),'Illy',font=face(42,'script'),fill=CREAM,anchor='lm')
    x=36+round(d.textlength('Illy',font=face(42,'script')))
    d.text((x,65),'adera',font=face(26),fill=CREAM,anchor='lm')
    d.text((655,60),'LE 9e ART',font=face(24),fill=YELLOW,anchor='rm')
    d.rectangle((36,98,650,103),fill='#745680')
    d.rectangle((36,98,36+round(614*global_progress),103),fill=YELLOW)
    # Bandeau compact constant + numéro de case : langage de la BD.
    label='LE SAVAIS-TU ?' if scene==1 else 'LA RÉVÉLATION' if scene==2 else 'À TON TOUR' if scene==5 else 'ARCHIVES DU SUJET'
    d.rounded_rectangle((36,130,278,175),radius=12,fill=NIGHT)
    d.text((48,152),label,font=face(17),fill=YELLOW,anchor='lm')
    d.rounded_rectangle((580,130,650,175),radius=10,fill=YELLOW)
    d.text((615,152),f'{scene:02d}',font=face(22),fill=NIGHT,anchor='mm')
    # Sous-titres dans la zone centrale, hors boutons de droite et légende basse.
    from reel_alignment import active_word
    caption_layer(d,beat['text'],t,947-round(15*(1-ease(min(1,local/5)))),active_word(beat.get('word_times',[]),local/FPS))
    if scene==5:d.text((343,1095),'ANECDOTE DU 9e ART',font=face(22),fill=YELLOW,anchor='mm')
    return im

def audio_track(beats,wavs,out):
    """Voix au premier plan, lit rythmique original et ducking par enveloppe.
    Aucun morceau tiers, aucune musique commerciale ni prélèvement sonore."""
    rate=48000;track=array.array('h');position=0;envelope=0.
    for i,(beat,wav) in enumerate(zip(beats,wavs)):
        with wave.open(str(wav),'rb') as f:
            if f.getframerate()!=rate or f.getnchannels()!=1 or f.getsampwidth()!=2:raise ValueError('PCM incohérent')
            samples=array.array('h',f.readframes(f.getnframes()))
        target=round(beat['frames']*rate/FPS)
        if len(samples)>target:raise ValueError('Voix coupée')
        samples.extend([0]*(target-len(samples)))
        change=i==0 or beat['scene']!=beats[i-1]['scene']
        for n,sample in enumerate(samples):
            t=(position+n)/rate
            envelope=max(abs(sample),envelope*.9995)
            duck=.28 if envelope>1600 else .7
            # Percussions synthétisées originales à 104 BPM, très discrètes.
            phase=t%(60/104)
            kick=math.sin(2*math.pi*(72*phase-30*phase*phase))*math.exp(-phase*32)*360
            tick_phase=t%(30/104)
            tick=(math.sin(2*math.pi*1230*tick_phase)+.4*math.sin(2*math.pi*2320*tick_phase))*math.exp(-tick_phase*85)*115
            local=n/rate
            swoosh=math.sin(2*math.pi*(155*local+400*local*local))*math.exp(-local*34)*420 if change and local<.14 else 0
            samples[n]=max(-30000,min(30000,round(sample+(kick+tick)*duck+swoosh)))
        track.extend(samples);position+=target
    # Préserver la narration complète. Très courte extinction du lit sonore.
    with wave.open(str(out),'wb') as f:
        f.setnchannels(1);f.setsampwidth(2);f.setframerate(rate);f.writeframes(track.tobytes())

def render_video(files,fact,dest,*,root,lines,voice,synthesize,run,inspect,profile='A',archived_only=False):
    from reel_editorial import universe
    genre=universe(fact)
    from reel_archives import enrich
    archives=load_archives(files,fact,root)
    if not archived_only:archives=enrich(fact,archives,root)
    beats=script_beats(lines,archives,profile,genre)
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        from reel_alignment import LocalAligner
        aligner=LocalAligner()
        tmp=Path(tmp);wavs=[]
        for i,b in enumerate(beats):
            raw=tmp/f'{i:02d}.wav';pcm=tmp/f'{i:02d}_pcm.wav'
            synthesize(voice,b['text'],raw,scene=b['scene'])
            run('ffmpeg','-hide_banner','-loglevel','error','-y','-i',raw,'-af','highpass=f=75,acompressor=threshold=0.12:ratio=2:attack=15:release=100,loudnorm=I=-16:TP=-1.5:LRA=7','-ar','48000','-ac','1','-c:a','pcm_s16le',pcm)
            with wave.open(str(pcm),'rb') as f:seconds=f.getnframes()/f.getframerate()
            b['frames']=max(30,math.ceil((seconds+(.08 if profile=='B' else .14))*FPS));wavs.append(pcm)
            b['voice_seconds']=round(seconds,3)
        from reels_illyadera import spoken
        aligner.full_timings(wavs,beats,tmp/'voice_alignment.wav',FPS,spoken)
        from reel_video_archives import find as find_clips
        from reel_director import direct
        clips={} if archived_only else find_clips(fact,tmp)
        beats=direct(beats,archives,FPS,clips)
        total=sum(b['frames'] for b in beats);duration=total/FPS
        first_reveal=sum(b['frames'] for b in beats if b['scene']==1)/FPS
        if first_reveal>6:raise RuntimeError('Accroche trop longue : révélation après six secondes')
        if not 18<=duration<=60:raise RuntimeError('Durée narration hors fenêtre 18–60 s')
        audio=tmp/'voice_mix.wav';audio_track(beats,wavs,audio)
        video=tmp/'picture.mp4'
        cmd=['ffmpeg','-hide_banner','-loglevel','error','-y','-f','rawvideo','-pixel_format','rgb24','-video_size',f'{W}x{H}','-framerate',str(FPS),'-i','pipe:0','-an','-vf','scale=1080:1920:flags=lanczos,format=yuv420p','-c:v','libx264','-preset','veryfast','-crf','21','-threads','2',str(video)]
        from reel_motion import cover_frame
        opening=cover_frame(archives[1][0],lines[0],genre)
        opening.resize((1080,1920),Image.Resampling.LANCZOS).save(dest.parent/'cover.png')
        # La couverture est une vraie image de la vidéo, sélectionnable à 200 ms.
        from reel_transitions import choose,apply
        counter=0;previous_frame=None;previous_beat=None
        with (tmp/'ffmpeg.log').open('wb') as err:
            proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stderr=err)
            try:
                for b in beats:
                    mode=choose(previous_beat,b);b['transition']=mode
                    span=min(8,max(1,b['frames']//5))
                    for local in range(b['frames']):
                        shot=next(p for p in b['visual_plan'] if p['start']<=local<p['end'])
                        art=archives[shot['page']][0]
                        if shot.get('clip') in clips:
                            frames=clips[shot['clip']]['frames']
                            # Never loop an archive or fabricate additional motion.
                            idx=local-shot['start']
                            if idx<len(frames):art=frames[idx]
                        im=frame({**b,'variant':shot['variant']},art,local,b['frames'],counter/max(1,total-1))
                        if local<span and counter>=18:im=apply(previous_frame,im,mode,local/span)
                        if counter<12:im=opening
                        elif counter<18:im=Image.blend(opening,im,(counter-11)/6)
                        proc.stdin.write(im.tobytes());counter+=1
                    previous_frame=im;previous_beat=b
                proc.stdin.close()
                if proc.wait(timeout=120)!=0:raise RuntimeError('Encodage vidéo échoué')
            finally:
                if proc.poll() is None:proc.kill();proc.wait()
        pending=dest.with_name('reel.tmp.mp4')
        try:
            run('ffmpeg','-hide_banner','-loglevel','error','-y','-i',video,'-i',audio,'-map','0:v:0','-map','1:a:0','-c:v','copy','-c:a','aac','-b:a','160k','-ar','48000','-movflags','+faststart',pending)
            seconds=inspect(pending)
            if abs(seconds-duration)>.20:raise RuntimeError('Désynchronisation audio vidéo')
            from reel_quality import inspect as inspect_av
            quality=inspect_av(pending,duration)
            pending.replace(dest)
        finally:pending.unlink(missing_ok=True)
        timeline={'version':STUDIO_VERSION,'profile':profile,'duration':seconds,'fps':FPS,'shots':sum(len(b['visual_plan']) for b in beats),'archive_count':len(archives),
                  'archives':[p for _,p in archives.values()],'beats':beats,'audio':'voix française Piper, lit rythmique original 104 BPM et ducking',
                  'source_image_generation':False,'subtitle_alignment':'horodatages acoustiques Whisper, groupes de repli sans surlignage',
                  'aligned_words':sum(sum(w is not None for w in b['word_times']) for b in beats),
                  'total_words':sum(len(b['text'].split()) for b in beats),'alignment_error':aligner.error,
                  'thumbnail_offset_ms':200,'cover_sha256':hashlib.sha256((dest.parent/'cover.png').read_bytes()).hexdigest(),
                  'layers':'fond indépendant, archive au premier plan, cadre, ombre et graphismes',
                  'universe':genre,'narration':'Piper, groupes syntaxiques et débit adapté à chaque étape',
                  'first_reveal_s':round(first_reveal,2),'script':lines,'quality':quality,
                  'archive_used_count':len({p['page'] for b in beats for p in b['visual_plan']}),
                  'video_archives':[c['proof'] for k,c in clips.items() if any(p.get('clip')==k for b in beats for p in b['visual_plan'])],
                  'direction':'decoupage par scene, duree, dates et types de plans',
                  'transitions':list(dict.fromkeys(b['transition'] for b in beats))}
        from reel_review import verify_timeline,contact_sheet
        timeline['review']=verify_timeline(timeline)
        contact_sheet(dest,timeline,dest.parent/'review.jpg')
        timeline['review']['contact_sheet_sha256']=hashlib.sha256((dest.parent/'review.jpg').read_bytes()).hexdigest()
        (dest.parent/'montage.json').write_text(json.dumps(timeline,ensure_ascii=False,indent=2),encoding='utf8')
    return seconds
