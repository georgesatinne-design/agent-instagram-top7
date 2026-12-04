"""Estelle first, with measured scene boundaries and actual recognized words.
A successful reading is never replaced because another scene failed.
"""
import math,re,subprocess
from pathlib import Path
from difflib import SequenceMatcher
from reel_voice_native import recognize
from reel_voice_language import tokens,spoken_dates
from reel_parolier import spoken
from reel_recovery import atomic,sha
from reel_factory_media import need
import numpy as np
import soundfile as sf
def normalized(text):
    # Explicit French acoustic variants, not arbitrary name substitutions.
    aliases={'tournez':'tourner','retournez':'retourner','tourné':'tourner','retourné':'retourner'}
    return [aliases.get(w,w) for w in tokens(text)]
def matched_words(text,heard):
    expected=normalized(text);observed=[]
    for w in heard:
        observed.extend((x,float(w['start']),float(w['end'])) for x in normalized(w['word']))
    found={}
    for m in SequenceMatcher(None,expected,[w[0] for w in observed],autojunk=False).get_matching_blocks():
        for i in range(m.size):found[m.a+i]=observed[m.b+i]
    return expected,found
def captions(text,found,start,end):
    parts=text.split();offsets=[0]
    for word in parts:offsets.append(offsets[-1]+len(normalized(word)))
    result=[];i=0
    while i<len(parts):
        j=min(len(parts),i+4)
        match=next((found[k][1] for k in range(offsets[i],offsets[j]) if k in found),None)
        if match is None:
            # A cue without a recognized anchor is not assigned an invented time.
            return None
        t=max(start,min(end-.02,start+match))
        if result and t<=result[-1]['start']+.02:
            if len(result[-1]['text'].split())+j-i>7:return None
            result[-1]['text']+=' '+' '.join(parts[i:j])
        else:result.append({'start':t,'text':' '.join(parts[i:j])})
        i=j
    if not result:return None
    result[0]['start']=start;return result
def synth(text,path,language='french_24l'):
    raw=path.with_name(path.stem+'_raw.wav')
    subprocess.run(['pocket-tts','generate','--language',language,'--voice','estelle','--text',spoken(spoken_dates(text)),'--output-path',str(raw)],check=True,timeout=180)
    subprocess.run(['ffmpeg','-v','error','-y','-i',str(raw),'-af','highpass=f=65','-ar','48000','-ac','1','-c:a','pcm_s16le',str(path)],check=True,timeout=30)
    data,sr=sf.read(path)
    need(data.ndim==1 and sr==48000 and np.isfinite(data).all() and len(data)>sr*.4,'Voix invalide')
    active=np.flatnonzero(np.abs(data)>.004)
    need(len(active)>0,'Voix silencieuse')
    data=data[max(0,active[0]-int(sr*.05)):min(len(data),active[-1]+int(sr*.10))]
    sf.write(path,data,sr,subtype='PCM_16')
    return data
def take_scene(scene,out,index):
    errors=[];best=None
    for language in ('french_24l','french'):
        p=out/f'scene_{index:02d}_{language}.wav'
        try:
            data=synth(scene['voice'],p,language)
        except (ValueError,RuntimeError,OSError,subprocess.SubprocessError) as e:
            errors.append({'language':language,'error':str(e)});continue
        heard=[]
        try:heard=recognize(p)
        except (ValueError,RuntimeError,OSError,ImportError) as e:errors.append({'language':language,'asr_error':str(e)})
        expected,found=matched_words(scene['voice'],heard);coverage=len(found)/max(1,len(expected))
        duration=len(data)/48000
        caps=captions(scene['voice'],found,0.,duration)
        verified=coverage>=.85 and caps is not None
        # Rotation is a dedicated spoken command. Its PCM scene boundary
        # is known even if the recognizer fails to identify the first word.
        anchor=found[0][1] if scene.get('fixed') and 0 in found else 0.
        candidate=(data,caps or [],anchor,coverage,language,heard,p,verified)
        if best is None or (verified,coverage)>(best[7],best[3]):best=candidate
        if verified:break
    if best is None:raise ValueError('Aucune prise Estelle exploitable : '+str(errors))
    data,caps,anchor,coverage,language,heard,p,verified=best
    # An unaligned scene is an explicitly incomplete preview, never a
    # verified caption sequence. Do not invent timing or substitute SIWIS.
    atomic(out/f'scene_{index:02d}_voice.json',{'voice':'estelle','language':language,'sha256':sha(p),'coverage':coverage,'heard':heard,'anchor':anchor,'failures':errors,'captions_verified':verified})
    return data,caps,anchor,coverage,verified
def produce_voice(story,out):
    out.mkdir(parents=True,exist_ok=True);signals=[];timeline=[];offset=0.;coverage=[];issues=[]
    for i,s in enumerate(story['scenes']):
        data,caps,anchor,q,verified=take_scene(s,out,i)
        pause=.16 if i<len(story['scenes'])-1 else .25
        if s.get('fixed'):pause=max(pause,.82-(len(data)/48000-anchor))
        duration=len(data)/48000+pause
        if not verified:issues.append('Scène '+str(i+1)+' : reconnaissance ou sous-titres incomplets')
        timeline.append({**s,'start':offset,'end':offset+duration,'action_at':offset+anchor,'captions':[{**c,'start':offset+c['start']} for c in caps]})
        signals.extend((data,np.zeros(round(48000*pause))));offset+=duration;coverage.append(q)
    audio=out/'voice.wav';sf.write(audio,np.concatenate(signals),48000,subtype='PCM_16')
    duration=sf.info(audio).duration;timeline[-1]['end']=duration
    atomic(out/'voice_audit.json',{'voice':'estelle','coverage':min(coverage),'scene_coverages':coverage,'sha256':sha(audio),'duration':duration,'issues':issues,'human_listening_required':True})
    return audio,timeline,duration,min(coverage)
