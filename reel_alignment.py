"""Alignement acoustique local des sous-titres.
Les mots affichés proviennent exclusivement du scénario validé.
En cas de reconnaissance incertaine, le groupe reste lisible sans surlignage trompeur.
"""
import math,re,unicodedata
from difflib import SequenceMatcher

def normalized(text):
    return ''.join(c for c in unicodedata.normalize('NFKD',text.casefold()) if c.isalnum() and not unicodedata.combining(c))

def align_words(text,recognized,duration):
    tokens=text.split()
    indices=[i for i,x in enumerate(tokens) if normalized(x)]
    expected=[normalized(tokens[i]) for i in indices]
    seen=[]
    for w in recognized:
        try:
            if normalized(str(w[0])):seen.append((normalized(str(w[0])),float(w[1]),float(w[2]),float(w[3])))
        except (TypeError,ValueError,IndexError):continue
    result=[None]*len(tokens)
    match=SequenceMatcher(None,expected,[w[0] for w in seen],autojunk=False)
    previous=0.
    for block in match.get_matching_blocks():
        for k in range(block.size):
            j=indices[block.a+k];_,start,end,confidence=seen[block.b+k]
            if not all(math.isfinite(x) for x in (start,end,confidence)):continue
            if confidence<.45 or start<previous-.04 or end<=start or start<0 or end>duration+.12:continue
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
            self.model=WhisperModel('base',device='cpu',compute_type='int8',cpu_threads=2,num_workers=1)
        except Exception as exc:
            self.error=type(exc).__name__;print('REEL_ALIGNMENT_INIT',self.error,str(exc)[:180])
    def timings(self,path,text,duration):
        if self.model is None:return [None]*len(text.split())
        try:
            # Passer un tableau PCM float32 16 kHz, indépendant du décodeur PyAV.
            import numpy as np
            import subprocess
            pcm=subprocess.run(['ffmpeg','-v','error','-i',str(path),'-ar','16000','-ac','1','-f','f32le','pipe:1'],check=True,capture_output=True,timeout=30)
            audio=np.frombuffer(pcm.stdout,dtype='<f4').copy()
            segments,_=self.model.transcribe(audio,language='fr',beam_size=3,word_timestamps=True,condition_on_previous_text=False,temperature=0.0,vad_filter=False)
            heard=[(w.word,w.start,w.end,w.probability) for segment in segments for w in (segment.words or [])]
            return align_words(text,heard,duration)
        except Exception as exc:
            self.error=type(exc).__name__;print('REEL_ALIGNMENT_WORDS',self.error,str(exc)[:180])
            return [None]*len(text.split())

def active_word(timings,seconds):
    return next((i for i,w in enumerate(timings) if w and w['start']<=seconds<w['end']),None)
