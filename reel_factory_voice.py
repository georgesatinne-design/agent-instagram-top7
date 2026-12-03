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
            # Merge a wholly unrecognized group into the previous cue; no
            # fabricated timestamp. Exact script is preserved.
            if result:result[-1]['text']+=' '+' '.join(parts[i:j])
            else:raise ValueError('Début de sous-titre non reconnu')
        else:
            t=max(start,min(end-.02,start+match))
            if result and t<=result[-1]['start']+.02:result[-1]['text']+=' '+' '.join(parts[i:j])
            else:result.append({'start':t,'text':' '.join(parts[i:j])})
        i=j
    need(result,'Sous-titres absents');result[0]['start']=start
    return result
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
    errors=[]
    for language in ('french_24l','french'):
        p=out/f'scene_{index:02d}_{language}.wav'
        try:
            data=synth(scene['voice'],p,language);heard=recognize(p);expected,found=matched_words(scene['voice'],heard)
            coverage=len(found)/max(1,len(expected))
            need(coverage>=.85,'Reconnaissance insuffisante '+str(round(coverage,3)))
            need(any(i in found for i in range(min(2,len(expected)))),'Début oral non reconnu')
            if scene['anchor']:
                q=normalized(scene['anchor']);hits=[i for i in range(len(expected)-len(q)+1) if expected[i:i+len(q)]==q]
                need(len(hits)==1 and hits[0] in found,'Action non reconnue')
                anchor=found[hits[0]][1]
            else:anchor=0.
            caps=captions(scene['voice'],found,0.,len(data)/48000)
            atomic(out/f'scene_{index:02d}_voice.json',{'voice':'estelle','language':language,'sha256':sha(p),'coverage':coverage,'heard':heard,'anchor':anchor,'failures':errors})
            return data,caps,anchor,coverage
        except (ValueError,RuntimeError,OSError,subprocess.SubprocessError) as e:
            errors.append({'language':language,'error':str(e)})
    atomic(out/f'scene_{index:02d}_voice_error.json',errors)
    raise ValueError('Estelle : scène '+str(index)+' non reconnue; réécrire seulement cette scène : '+str(errors))
def produce_voice(story,out):
    out.mkdir(parents=True,exist_ok=True);signals=[];timeline=[];offset=0.;coverage=[]
    for i,s in enumerate(story['scenes']):
        data,caps,anchor,q=take_scene(s,out,i)
        # Exact boundaries come from measured individual PCM segments.
        pause=.16 if i<len(story['scenes'])-1 else .25
        duration=len(data)/48000+pause
        timeline.append({**s,'start':offset,'end':offset+duration,'action_at':offset+anchor,'captions':[{**c,'start':offset+c['start']} for c in caps]})
        signals.extend((data,np.zeros(round(48000*pause))));offset+=duration;coverage.append(q)
    audio=out/'voice.wav';sf.write(audio,np.concatenate(signals),48000,subtype='PCM_16')
    duration=sf.info(audio).duration;timeline[-1]['end']=duration
    atomic(out/'voice_audit.json',{'voice':'estelle','coverage':min(coverage),'scene_coverages':coverage,'sha256':sha(audio),'duration':duration,'human_listening_required':True})
    return audio,timeline,duration,min(coverage)
