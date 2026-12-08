"""Alignement acoustique local des sous-titres.
Les mots affichés proviennent exclusivement du scénario validé.
En cas de reconnaissance incertaine, le groupe reste lisible sans surlignage trompeur.
"""
import math,re,unicodedata

def normalized(text):
    return ''.join(c for c in unicodedata.normalize('NFKD',text.casefold()) if c.isalnum() and not unicodedata.combining(c))

def align_words(text,recognized,duration,spoken_text=None,*,min_coverage=.70):
    """Aligner des formes exactes, y compris les contractions découpées par ASR.

    Un mot affiché peut correspondre à plusieurs mots entendus, jamais
    l'inverse : aucune subdivision temporelle inventée. Le seuil acoustique
    et le seuil de couverture historique sont conservés.
    """
    from functools import lru_cache
    tokens=text.split()
    result=[None]*len(tokens)
    if not math.isfinite(duration) or duration<=0:return result
    indices=[i for i,t in enumerate(tokens) if normalized(t)]
    spoken_tokens=(spoken_text or text).split()
    variants=[]
    for i in indices:
        forms={normalized(tokens[i])}
        if len(spoken_tokens)==len(tokens):forms.add(normalized(spoken_tokens[i]))
        variants.append(forms-{''})
    seen=[]
    for w in recognized:
        try:
            word=normalized(str(w[0]));start,end,confidence=map(float,w[1:4])
        except (TypeError,ValueError,IndexError):continue
        if not word or not all(math.isfinite(x) for x in (start,end,confidence)):continue
        if not .45<=confidence<=1 or not 0<=start<min(end,duration) or end>duration+.12:
            # Keep an explicit barrier: a rejected word cannot silently join two fragments.
            seen.append(None);continue
        seen.append((word,start,min(end,duration),confidence))
    if len(seen)>200 or len(indices)>100:return result

    @lru_cache(maxsize=None)
    def best(i,j):
        if i>=len(indices) or j>=len(seen):return (0,0.,())
        options=[best(i+1,j),best(i,j+1)]
        joined='';previous=None
        for k in range(j,min(j+3,len(seen))):
            row=seen[k]
            if row is None:break
            word,start,end,confidence=row
            if previous is not None and not -.04<=start-previous<=.16:break
            previous=end;joined+=word
            if joined not in variants[i]:continue
            first=seen[j];score=min(r[3] for r in seen[j:k+1])
            count,total,tail=best(i+1,k+1)
            options.append((count+1,total+score,((i,first[1],end),)+tail))
        return max(options,key=lambda x:(x[0],x[1]))

    _,_,matches=best(0,0)
    previous=0.
    for i,start,end in matches:
        if start<previous-.04 or round(start,3)>=round(end,3):continue
        j=indices[i];result[j]={'word':tokens[j],'start':round(start,3),'end':round(end,3)}
        previous=end
    coverage=sum(x is not None for x in result)/max(1,len(indices))
    return result if coverage>=min_coverage else [None]*len(tokens)

def combine_timings(first,second,text):
    """Combine measured intervals only when both passes agree on shared anchors.

    Prefer one complete pass on disagreement; never manufacture a timestamp.
    """
    count=sum(bool(normalized(x)) for x in text.split())
    empty=[None]*len(text.split())
    if not count or len(first)!=len(empty) or len(second)!=len(empty):return empty
    best=max((first,second),key=lambda rows:sum(w is not None for w in rows))
    anchors=[(a,b) for a,b in zip(first,second) if a and b]
    compatible=bool(anchors) and all(abs(a['start']-b['start'])<=.12 and abs(a['end']-b['end'])<=.12 for a,b in anchors)
    if compatible:
        other=second if best is first else first
        merged=[a or b for a,b in zip(best,other)]
        present=[w for w in merged if w]
        if all(a['end']<=b['start']+.04 for a,b in zip(present,present[1:])):
            best=merged
    return best if sum(w is not None for w in best)/count>=.70 else empty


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
            full=align_words(b['text'],local,duration,spoken(b['text']),min_coverage=0.)
            if sum(x is not None for x in full)<.85*sum(bool(normalized(x)) for x in b['text'].split()):
                short=align_words(b['text'],self.recognize(wav),duration,spoken(b['text']),min_coverage=0.)
                full=combine_timings(full,short,b['text'])
            elif sum(x is not None for x in full)<.70*sum(bool(normalized(x)) for x in b['text'].split()):
                full=[None]*len(b['text'].split())
            b['word_times']=full
            cursor+=span
        return beats

def active_word(timings,seconds):
    return next((i for i,w in enumerate(timings) if w and w['start']<=seconds<w['end']),None)
