"""Voix Kyutai Estelle approuvée; nouvelle prise pour le nouveau scénario.
Aucun autre moteur de secours. Relecture ASR de la piste après adaptation du débit.
Laboratoire seulement: publication conditionnée à la vérification des licences."""
import hashlib,json,re,subprocess
from pathlib import Path
from reel_parolier import spoken
from reel_sync_story import tokens
from difflib import SequenceMatcher
def recognize(path):
    from faster_whisper import WhisperModel
    model=WhisperModel('small',device='cpu',compute_type='int8',cpu_threads=4)
    segments,_=model.transcribe(str(path),language='fr',word_timestamps=True,beam_size=5,temperature=0.0,condition_on_previous_text=False)
    return [{'word':w.word,'start':float(w.start),'end':float(w.end),'confidence':float(w.probability)} for s in segments for w in s.words or [] if w.start is not None and w.end is not None and w.probability is not None]
def subject_tokens(text):
    # Homophonie orthographique du nom propre, jamais substitution d'un autre sujet.
    words=tokens(text)
    return ['kat' if w=='cat' and i>0 and words[i-1]=='krazy' else w for i,w in enumerate(words)]

def _take(manifest,casting,out):
    import soundfile as sf
    import numpy as np
    text=' '.join(b['text'] for b in manifest['beats'])
    raw=out/'voice_raw.wav';audio=out/'voix.wav'
    subprocess.run(['pocket-tts','generate','--language','french_24l','--voice','estelle','--text',spoken(text),'--output-path',str(raw)],check=True,timeout=900)
    samples,sr=sf.read(raw);duration=len(samples)/sr
    if not np.isfinite(samples).all() or duration<15 or np.max(np.abs(samples))<.005:raise ValueError('Prise invalide')
    words=len(re.findall(r"\b[\w]+(?:['’-][\w]+)*\b",text))
    ratio=max(.94,min(1.12,184/(words*60/duration)))
    subprocess.run(['ffmpeg','-v','error','-y','-i',str(raw),'-af',f'highpass=f=65,loudnorm=I=-16:TP=-2:LRA=9,atempo={ratio:.8f}','-ar','48000','-ac','1','-c:a','pcm_s16le',str(audio)],check=True)
    # Trim only leading measured silence, leave consonants and internal pauses.
    data,sr=sf.read(audio);active=np.flatnonzero(np.abs(data)>.004)
    if len(active):
        begin=max(0,int(active[0])-int(.055*sr))
        if begin>0:sf.write(audio,data[begin:],sr,subtype='PCM_16')
    heard=recognize(audio);expected=subject_tokens(text);observed=subject_tokens(' '.join(w['word'] for w in heard))
    match=SequenceMatcher(None,expected,observed,autojunk=False);coverage=sum(b.size for b in match.get_matching_blocks())/max(1,len(expected))
    prefix=subject_tokens(manifest['hook']['spoken_prefix'])
    (out/'voice_recognition_debug.json').write_text(json.dumps({'heard':heard,'expected_prefix':prefix,'observed_prefix':observed[:len(prefix)],'coverage':coverage},ensure_ascii=False,indent=2))
    if not heard or heard[0]['start']>.35 or observed[:len(prefix)]!=prefix:raise ValueError('Sujet non entendu dès l’ouverture')
    if coverage<.86 or any(op in ('insert','replace') and d-c>=6 for op,a,b,c,d in match.get_opcodes()):raise ValueError('Lecture à vérifier')
    audit={'engine':'kyutai','voice':'estelle','language':'french_24l','heard':heard,'coverage':coverage,'tempo':ratio,'wpm':words*60/sf.info(audio).duration,'sha256':hashlib.sha256(audio.read_bytes()).hexdigest(),'publication':False}
    (out/'voice_audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2))
    return audio,audit

def prepare_voice(manifest,casting,out):
    errors=[]
    for i in range(3):
        folder=out/('voice_take_'+str(i+1));folder.mkdir(exist_ok=True)
        try:return _take(manifest,casting,folder)
        except ValueError as exc:
            errors.append(str(exc));print('VOICE_TAKE_REJECTED',i+1,str(exc))
    raise ValueError('Trois prises non conformes : '+str(errors))
