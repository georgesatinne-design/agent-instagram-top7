"""Casting local français. Sélection technique provisoire; écoute et droits obligatoires."""
import hashlib,json,re,subprocess,os,wave
from pathlib import Path
from reel_parolier import spoken
from reel_voice_language import tokens, spoken_dates
from functools import lru_cache
from difflib import SequenceMatcher
@lru_cache(maxsize=1)
def recognition_model():
    from faster_whisper import WhisperModel
    return WhisperModel('small',device='cpu',compute_type='int8',cpu_threads=4)
def recognize(path):
    model=recognition_model()
    segments,_=model.transcribe(str(path),language='fr',word_timestamps=True,beam_size=5,temperature=0.0,condition_on_previous_text=False)
    return [{'word':w.word,'start':float(w.start),'end':float(w.end),'confidence':float(w.probability)} for s in segments for w in s.words or [] if w.start is not None and w.end is not None and w.probability is not None]
def subject_tokens(text):
    # Homophonie orthographique du nom propre, jamais substitution d'un autre sujet.
    words=tokens(text)
    return ['kat' if w=='cat' and i>0 and words[i-1]=='krazy' else w for i,w in enumerate(words)]

def _take(manifest,casting,out,*,segmented=False,engine='estelle'):
    import soundfile as sf
    import numpy as np
    text=' '.join(b['text'] for b in manifest['beats'])
    raw=out/'voice_raw.wav';audio=out/'voix.wav'
    from reel_voice_language import year
    def synth(phrase,path):
        # Spell out years for the voice; canonical written script remains unchanged.
        phrase=re.sub(r'(?<![\w.,])(?:18\d{2}|19\d{2}|20\d{2})(?!\w|[.,]\d)',lambda m:year(int(m.group())),phrase)
        if engine in ('estelle','estelle_fr6'):
            subprocess.run(['pocket-tts','generate','--language','french_24l' if engine=='estelle' else 'french','--voice','estelle','--text',spoken(phrase),'--output-path',str(path)],check=True,timeout=180)
        elif engine in ('supertonic_F3','supertonic_M1'):
            from reel_voice_alternate import synthesize
            synthesize(spoken(phrase),path,engine.split('_')[1])
        elif engine=='siwis':
            from piper import PiperVoice,SynthesisConfig
            model=Path(os.environ.get('ILLYADERA_VOICE_MODEL','/tmp/illyadera-voice/fr_FR-siwis-medium.onnx'))
            if not model.is_file() or not model.with_suffix('.onnx.json').is_file():raise ValueError('Modèle SIWIS absent')
            voice=PiperVoice.load(str(model),use_cuda=False)
            with wave.open(str(path),'wb') as f:voice.synthesize_wav(spoken(phrase),f,syn_config=SynthesisConfig())
        else:raise ValueError('Moteur non autorisé')
    if segmented:
        # Keep the opening separate and group remaining narrative units.
        beats=manifest['beats'];parts=[b['text'] for b in beats] if segmented=='beats' else [beats[0]['text'],' '.join(b['text'] for b in beats[1:])]
        segments=[];rate=None
        for i,phrase in enumerate(parts):
            target=out/f'part_{i}.wav';synth(phrase,target)
            signal,sr=sf.read(target)
            if signal.ndim!=1 or not np.isfinite(signal).all() or (rate is not None and sr!=rate):raise ValueError('Segment audio invalide')
            rate=sr;segments.append(signal)
        joined=[]
        for i,sig in enumerate(segments):
            if i:joined.append(np.zeros(int(rate*.10)))
            joined.append(sig)
        sf.write(raw,np.concatenate(joined),rate,subtype='PCM_16')
    else:synth(text,raw)
    samples,sr=sf.read(raw);duration=len(samples)/sr
    if not np.isfinite(samples).all() or duration<float(casting.get('preview_min_seconds',15)) or np.max(np.abs(samples))<.005:raise ValueError('Prise invalide : durée, amplitude ou données audio')
    words=len(tokens(text))
    natural_wpm=words*60/duration
    # Do not accelerate a natural reading merely to hit a nominal duration.
    ratio=max(.90,min(1.,170/natural_wpm)) if natural_wpm>170 else 1.
    subprocess.run(['ffmpeg','-v','error','-y','-i',str(raw),'-af',f'highpass=f=65,loudnorm=I=-16:TP=-2:LRA=9,atempo={ratio:.8f}','-ar','48000','-ac','1','-c:a','pcm_s16le',str(audio)],check=True)
    # Trim only leading measured silence, leave consonants and internal pauses.
    data,sr=sf.read(audio);active=np.flatnonzero(np.abs(data)>.004)
    if len(active):
        begin=max(0,int(active[0])-int(.055*sr))
        if begin>0:sf.write(audio,data[begin:],sr,subtype='PCM_16')
    heard=recognize(audio);expected=subject_tokens(text);observed=subject_tokens(' '.join(w['word'] for w in heard))
    match=SequenceMatcher(None,expected,observed,autojunk=False);coverage=sum(b.size for b in match.get_matching_blocks())/max(1,len(expected))
    prefix=subject_tokens(manifest['hook']['spoken_prefix'])
    (out/'voice_recognition_debug.json').write_text(json.dumps({'heard':heard,'expected_prefix':prefix,'observed_prefix':observed[:len(prefix)],'expected':expected,'observed':observed,'coverage':coverage,'opcodes':match.get_opcodes(),'segmented':segmented},ensure_ascii=False,indent=2))
    if not heard or heard[0]['start']>.35 or observed[:len(prefix)]!=prefix:raise ValueError('Sujet non entendu dès l’ouverture')
    if coverage<.86 or any(op in ('insert','replace') and d-c>=6 for op,a,b,c,d in match.get_opcodes()):raise ValueError('Lecture à vérifier')
    audit={'engine':'kyutai' if engine.startswith('estelle') else 'supertonic' if engine.startswith('supertonic_') else 'piper','voice':engine,'language':'french_24l' if engine=='estelle' else 'french' if engine=='estelle_fr6' else 'fr' if engine.startswith('supertonic_') else 'fr_FR-siwis-medium','heard':heard,'coverage':coverage,'tempo':ratio,'natural_wpm':natural_wpm,'segmented':segmented,'wpm':words*60/sf.info(audio).duration,'sha256':hashlib.sha256(audio.read_bytes()).hexdigest(),'publication':False}
    (out/'voice_audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2))
    return audio,audit

def rank_technical(rows):
    return sorted([r for r in rows if r.get('status')=='ELIGIBLE_TECHNIQUE'],key=lambda r:(-r['coverage'],abs(r['wpm']-155),r['engine'],r['attempt']))

def prepare_voice(manifest,casting,out):
    from reel_semantic_planner import align
    rows=[];accepted={}
    for engine in ('estelle','siwis'):
        for i in range(2):
            folder=out/f'casting_{engine}_{i+1}';folder.mkdir(exist_ok=True)
            row={'engine':engine,'attempt':i+1,'folder':folder.name,'status':'REFUSE','perceptual_review':False}
            try:
                voice,audit=_take(manifest,casting,folder,segmented=i>0,engine=engine)
                with wave.open(str(voice),'rb') as f:duration=f.getnframes()/f.getframerate()
                align(manifest['beats'],audit['heard'],duration,1)
                row.update(status='ELIGIBLE_TECHNIQUE',coverage=audit['coverage'],wpm=audit['wpm'],duration_s=duration,sha256=audit['sha256'])
                accepted[(engine,i+1)]=(voice,audit)
            except (ValueError,RuntimeError,ImportError,OSError,subprocess.SubprocessError) as exc:
                row['reason']=str(exc)
                print('CASTING_REFUSE',engine,i+1,str(exc))
            rows.append(row)
            if row['status']=='ELIGIBLE_TECHNIQUE':break
    ranked=rank_technical(rows);choice=ranked[0] if ranked else None
    report={'candidates':rows,'selected_technical':choice,'perceptual_winner':None,'publication_allowed':False,
            'criteria':'Même scénario, ouverture et couverture ASR, alignement, débit proche de 155; naturel, émotion et diction à écouter.',
            'rights_review_required':True}
    (out/'voice_comparison.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    if not choice:raise ValueError('Aucune voix techniquement admissible')
    voice,audit=accepted[(choice['engine'],choice['attempt'])]
    audit['selection']='provisoire technique, écoute et droits requis'
    return voice,audit
