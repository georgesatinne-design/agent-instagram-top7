"""Laboratoire narration longue. Deux prises vocales, montage sur temps acoustiques.
Pas de Buffer, ni de remplacement silencieux d'un moteur refusé."""
import argparse,json,math,subprocess,wave
from pathlib import Path
from difflib import SequenceMatcher
import numpy as np
from PIL import Image,ImageDraw
from reel_parolier import script,spoken,FORMAT,SERIES
import reel_pilot as p
from reel_alignment import normalized

DIRECTION="A native metropolitan French adult storyteller, warm mid-low register, conversational, like telling a surprising true story to a friend. Clear French vowels and natural liaisons. Subtle amused curiosity, natural breathing and pauses, contrast the reveal and land the final joke. Not a commercial announcer, not theatrical, not monotone. Speak only the supplied French text."
def generate(engine,story,out):
    import torch,soundfile as sf
    torch.set_num_threads(4)
    torch.manual_seed(42)
    text=' '.join(spoken(b['text']) for b in story['beats'])
    if engine=='qwen':
        from qwen_tts import Qwen3TTSModel
        model=Qwen3TTSModel.from_pretrained('Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign',device_map='cpu',dtype=torch.float32,attn_implementation='sdpa')
        wavs,sr=model.generate_voice_design(text=text,language='French',instruct=DIRECTION,max_new_tokens=4096)
        raw=np.asarray(wavs[0],dtype=np.float32).reshape(-1)
    elif engine=='chatterbox':
        from chatterbox.mtl_tts import ChatterboxMultilingualTTS
        model=ChatterboxMultilingualTTS.from_pretrained(device='cpu')
        sr=model.sr;pieces=[]
        # Deux longues prises, et non une génération pour chaque phrase.
        for beats in (story['beats'][:3],story['beats'][3:]):
            paragraph=' '.join(spoken(b['text']) for b in beats)
            wav=model.generate(paragraph,language_id='fr',exaggeration=.55,cfg_weight=.40)
            pieces.append(wav.detach().cpu().numpy().reshape(-1))
        raw=np.concatenate([pieces[0],np.zeros(int(sr*.12),dtype=np.float32),pieces[1]])
    else:raise ValueError('Moteur refusé')
    if not np.isfinite(raw).all() or len(raw)<sr*20 or np.max(np.abs(raw))<.005:raise ValueError('Voix absente ou tronquée')
    sf.write(out/'voice_raw.wav',raw,sr)
    subprocess.run(['ffmpeg','-v','error','-y','-i',str(out/'voice_raw.wav'),'-af','highpass=f=65,loudnorm=I=-16:TP=-2:LRA=9','-ar','48000','-ac','1','-c:a','pcm_s16le',str(out/'voice.wav')],check=True,timeout=120)
def timing(story,out):
    from faster_whisper import WhisperModel
    model=WhisperModel('small',device='cpu',compute_type='int8',cpu_threads=4)
    seg,_=model.transcribe(str(out/'voice.wav'),language='fr',word_timestamps=True,beam_size=5,temperature=0.0,condition_on_previous_text=False)
    heard=[]
    for s in seg:
        for w in s.words or []:
            if w.start is not None and w.end is not None and w.probability is not None and w.end>w.start and normalized(w.word):heard.append((normalized(w.word),float(w.start),float(w.end),float(w.probability)))
    display=[];expected=[];groups=[]
    for b in story['beats']:
        tokens=[x for x in b['text'].split() if normalized(x)]
        sounds=[x for x in spoken(b['text']).split() if normalized(x)]
        if len(tokens)!=len(sounds):raise ValueError('Prononciation non bijective')
        start=len(display);display+=tokens;expected.extend(normalized(x) for x in sounds);groups.append((start,len(display)))
    def match(target):
        result={}
        for block in SequenceMatcher(None,target,[x[0] for x in heard],autojunk=False).get_matching_blocks():
            for i in range(block.size):
                w=heard[block.b+i]
                if w[3]>=.40:result[block.a+i]=w
        return result
    found=max((match(expected),match([normalized(x) for x in display])),key=len)
    with wave.open(str(out/'voice.wav'),'rb') as f:duration=f.getnframes()/f.getframerate()
    coverage=len(found)/len(display)
    (out/'transcription.json').write_text(json.dumps({'coverage':coverage,'duration':duration,'heard':heard},ensure_ascii=False,indent=2))
    if not 24<=duration<=75 or coverage<.60:raise ValueError(f'Voix à revoir: durée {duration:.1f}, correspondance {coverage:.1%}')
    bounds=[0.]
    for start,end in groups[1:]:
        options=[found[j][1] for j in range(start,min(start+3,end)) if j in found]
        if not options:raise ValueError('Début de scène non reconnu')
        bounds.append(options[0])
    bounds.append(duration)
    if any(b-a<1 for a,b in zip(bounds,bounds[1:])):raise ValueError('Découpage audio incohérent')
    scenes=[]
    for i,(start,end) in enumerate(groups):
        # Sous-titres par phrases respirables: temps de départ ancré sur un mot reconnu.
        captions=[]
        cursor=start
        while cursor<end:
            stop=min(end,cursor+7)
            if end-stop<3:stop=end
            candidates=[found[j][1] for j in range(cursor,min(stop,cursor+3)) if j in found]
            if cursor==start:t=bounds[i]
            elif candidates:t=candidates[0]
            else:
                captions[-1]['text']+=' '+' '.join(display[cursor:stop]);cursor=stop;continue
            captions.append({'start':t,'text':' '.join(display[cursor:stop])})
            cursor=stop
        scenes.append({'start':bounds[i],'end':bounds[i+1],'visual':story['beats'][i]['visual'],'captions':captions})
    return scenes,duration,coverage
def picture(arts,assets,scene,t,text):
    if scene=='context':
        im=Image.new('RGBA',(p.W,p.H),p.CREAM)
        p.photo(im,arts[0],(55,320,970,950),(.5,.5),1.01+.045*p.smooth(t))
        p.title(im,'KRAZY KAT',540,235,96)
        p.title(im,'GEORGE HERRIMAN',540,1310,58)
        im=im.convert('RGB')
    else:
        lookup={'hook':0,'conflict':1,'reveal':2,'police':3,'ending':4}
        # Existing motion-comic renderer with independent layers; suppress old subtitles.
        im=p.frame(arts,assets,lookup[scene],t,'')
    d=ImageDraw.Draw(im)
    d.rectangle((0,0,1080,180),fill=p.INK)
    d.text((55,76),FORMAT,font=p.font(57),fill=p.YELLOW,anchor='lm')
    d.text((55,136),SERIES,font=p.font(30),fill=p.CREAM,anchor='lm')
    d.text((1000,105),'Illyadera',font=p.font(38,True),fill=p.CREAM,anchor='rm')
    # No permanent giant lower third: actual speech captions remain safe of controls.
    if text:
        d.rectangle((0,1325,1080,1920),fill=p.INK)
        p.subtitle(im,text)
    return im
def produce(engine,out):
    out.mkdir(parents=True,exist_ok=True)
    story=script('krazykat-brique-amour')
    (out/'script.json').write_text(json.dumps(story,ensure_ascii=False,indent=2))
    generate(engine,story,out)
    scenes,duration,coverage=timing(story,out)
    arts=p.load();assets=p.make_assets(arts)
    n=math.ceil(duration*p.FPS)
    proc=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{p.W}x{p.H}','-r',str(p.FPS),'-i','pipe:0','-i',str(out/'voice.wav'),'-c:v','libx264','-preset','veryfast','-crf','20','-pix_fmt','yuv420p','-c:a','aac','-b:a','160k','-movflags','+faststart',str(out/'pilote.mp4')],stdin=subprocess.PIPE)
    try:
        for j in range(n):
            sec=j/p.FPS
            scene=next((x for x in scenes if x['start']<=sec<x['end']),scenes[-1])
            t=min(1.,(sec-scene['start'])/(scene['end']-scene['start']))
            caption=next((c['text'] for c in reversed(scene['captions']) if c['start']<=sec),'')
            proc.stdin.write(picture(arts,assets,scene['visual'],t,caption).tobytes())
        proc.stdin.close()
        if proc.wait(timeout=120):raise RuntimeError('Encodage échoué')
    finally:
        if proc.poll() is None:proc.kill();proc.wait()
    meta={'engine':engine,'duration':duration,'coverage':coverage,'scenes':scenes,'publication':False}
    (out/'pilot.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2))
    print('PILOTE_PAROLIER',engine,duration,coverage)
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--engine',choices=['qwen','chatterbox'],required=True);a.add_argument('--out',type=Path,required=True)
    args=a.parse_args();produce(args.engine,args.out)
