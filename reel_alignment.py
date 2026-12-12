"""Alignement acoustique local des sous-titres.
Les mots affichés proviennent exclusivement du scénario validé.
En cas de reconnaissance incertaine, le groupe reste lisible sans surlignage trompeur.
"""
import math,re,unicodedata
from difflib import SequenceMatcher

def normalized(text):
    return ''.join(c for c in unicodedata.normalize('NFKD',text.casefold()) if c.isalnum() and not unicodedata.combining(c))

def combiner_mesures(longue,courte):
    # Compléter uniquement les trous entre deux bornes compatibles.
    if len(longue)!=len(courte):raise ValueError('Transcriptions incompatibles')
    base,extra=sorted((longue,courte),key=lambda rows:sum(x is not None for x in rows),reverse=True)
    result=list(base)
    for i,word in enumerate(extra):
        if not word or result[i]:continue
        before=next((x['end'] for x in reversed(result[:i]) if x),0.)
        after=next((x['start'] for x in result[i+1:] if x),math.inf)
        if before<=word['start']<word['end']<=after:result[i]=word
    return result


def align_words(text,recognized,duration,spoken_text=None):
    tokens=text.split()
    indices=[i for i,x in enumerate(tokens) if normalized(x)]
    expected=[normalized(tokens[i]) for i in indices]
    spoken_tokens=(spoken_text or text).split()
    if len(spoken_tokens)==len(tokens):
        expected=[normalized(spoken_tokens[i]) for i in indices]
    canonical=[normalized(tokens[i]) for i in indices]
    seen=[]
    for w in recognized:
        try:
            if normalized(str(w[0])):seen.append((normalized(str(w[0])),float(w[1]),float(w[2]),float(w[3])))
        except (TypeError,ValueError,IndexError):continue
    result=[None]*len(tokens)
    # Deux transcriptions possibles : graphie originale et prononciation Piper.
    # Les mots affichés restent toujours ceux du scénario.
    def matching(target):
        match=SequenceMatcher(None,target,[w[0] for w in seen],autojunk=False)
        found={}
        for block in match.get_matching_blocks():
            for k in range(block.size):found[block.a+k]=seen[block.b+k]
        return found
    first=matching(canonical);second=matching(expected)
    # Choisir la correspondance monotone la plus complète, sans interpolation.
    found=max((first,second),key=len)
    previous=0.
    for i,(_,start,end,confidence) in sorted(found.items()):
        j=indices[i]
        if not all(math.isfinite(x) for x in (start,end,confidence)):continue
        if confidence<.45 or start<previous-.04 or end<=start or start<0 or start>=duration or end>duration+.12:continue
        result[j]={'word':tokens[j],'start':round(start,3),'end':round(min(end,duration),3)}
        previous=end
    coverage=sum(x is not None for x in result)/max(1,len(indices))
    # Ne pas inventer d'horodatages. Si le groupe est mal reconnu, pas de karaoké.
    return result if coverage>=.70 else [None]*len(tokens)


class LocalAligner:
    def __init__(self):
        self.model=None;self.error=None
        try:
            from faster_whisper import WhisperModel
            self.model=WhisperModel('small',device='cpu',compute_type='int8',cpu_threads=2,num_workers=1)
        except Exception as exc:
            self.error=type(exc).__name__;print('REEL_ALIGNMENT_INIT',self.error,str(exc)[:180])
    def recognize(self,path,prompt=None):
        if self.model is None:return []
        try:
            import numpy as np
            import subprocess
            pcm=subprocess.run(['ffmpeg','-v','error','-i',str(path),'-ar','16000','-ac','1','-f','f32le','pipe:1'],check=True,capture_output=True,timeout=30)
            audio=np.frombuffer(pcm.stdout,dtype='<f4').copy()
            segments,_=self.model.transcribe(audio,language='fr',beam_size=5,word_timestamps=True,condition_on_previous_text=False,temperature=0.0,vad_filter=False,initial_prompt=prompt)
            heard=[]
            for segment in segments:
                for w in segment.words or []:
                    try:
                        a,b,c=float(w.start),float(w.end),float(w.probability)
                        if all(math.isfinite(x) for x in (a,b,c)) and b>a:heard.append((w.word,a,b,c))
                    except (ValueError,TypeError):continue
            return heard
        except Exception as exc:
            self.error=type(exc).__name__;print('REEL_ALIGNMENT_WORDS',self.error,str(exc)[:180])
            return []
    def timings(self,path,text,duration,spoken_text=None):
        return align_words(text,self.recognize(path),duration,spoken_text)
    def full_timings(self,wavs,beats,path,fps,spoken):
        import wave
        # Une seule piste de voix avec exactement les silences du montage.
        with wave.open(str(path),'wb') as out:
            out.setnchannels(1);out.setsampwidth(2);out.setframerate(48000)
            for wav,b in zip(wavs,beats):
                with wave.open(str(wav),'rb') as src:raw=src.readframes(src.getnframes())
                target=round(b['frames']*48000/fps)*2
                if len(raw)>target:raise ValueError('Voix plus longue que son plan')
                out.writeframes(raw+b'\0'*(target-len(raw)))
        # Pas de scénario injecté comme prompt : éviter de dicter une transcription.
        heard=self.recognize(path)
        cursor=0.
        for b,wav in zip(beats,wavs):
            span=b['frames']/fps;duration=b['voice_seconds']
            local=[(word,max(0.,start-cursor),min(duration,end-cursor),prob)
                   for word,start,end,prob in heard
                   if cursor-.04<=start<cursor+duration and end<=cursor+duration+.10]
            full=align_words(b['text'],local,duration,spoken(b['text']))
            if sum(x is not None for x in full)<.85*sum(bool(normalized(x)) for x in b['text'].split()):
                short=self.timings(wav,b['text'],duration,spoken(b['text']))
                full=combiner_mesures(full,short)
            b['word_times']=full
            cursor+=span
        return beats

def active_word(timings,seconds):
    return next((i for i,w in enumerate(timings) if w and w['start']<=seconds<w['end']),None)
