"""Son original discret, pas de piste musicale sans licence. §69–77.
La voix validée est inchangée; un mix séparé stéréo est destiné à l'export."""
import json,re,subprocess,wave
from pathlib import Path
import numpy as np
def measure(path):
    r=subprocess.run(['ffmpeg','-hide_banner','-nostats','-i',str(path),'-af','loudnorm=I=-15:TP=-1.5:LRA=9:print_format=json','-f','null','-'],capture_output=True,check=True,timeout=90)
    t=r.stderr.decode('utf8','replace');j=json.loads(t[t.rfind('{'):t.rfind('}')+1])
    return {'integrated_lufs':float(j['input_i']),'true_peak_dbtp':float(j['input_tp'])}
def mix(voice,shots,out):
    with wave.open(str(voice),'rb') as f:
        rate=f.getframerate();n=f.getnframes()
    # Deterministic original percussive accents, no sampled third-party sound.
    data=np.zeros(n,dtype=np.float32);events=[]
    for s in shots:
        if s['sound'] not in ('soft_impact','reveal_tick','page_turn') or s.get('action_at') is None:continue
        at=s['action_at']+(.35 if s['sound']=='soft_impact' else 0)
        i=round(rate*at);length=min(int((.36 if s['sound']=='page_turn' else .15)*rate),n-i)
        if length<=0:continue
        t=np.arange(length)/rate;env=np.minimum(t/.008,1)*np.exp(-t*32)
        hz=125 if s['sound']=='soft_impact' else 520
        if s['sound']=='page_turn':
            rng=np.random.default_rng(2026+i);noise=rng.normal(0,1,length);noise=np.diff(np.r_[0,noise]);x=noise*np.sin(np.pi*t/max(t[-1],.001))**2*.008
        else:x=(np.sin(2*np.pi*hz*t)+.18*np.sin(2*np.pi*hz*1.83*t))*env*.025
        data[i:i+length]+=x.astype(np.float32);events.append({'at':at,'kind':s['sound'],'provenance':'synthèse procédurale originale, pas un enregistrement historique','peak_dBFS':round(20*np.log10(max(.000001,float(np.max(np.abs(x))))),2)})
    sfx=out/'sfx.wav'
    with wave.open(str(sfx),'wb') as f:f.setnchannels(1);f.setsampwidth(2);f.setframerate(rate);f.writeframes((np.clip(data,-1,1)*32767).astype('<i2').tobytes())
    mixpath=out/'mix.wav'
    subprocess.run(['ffmpeg','-v','error','-y','-i',str(voice),'-i',str(sfx),'-filter_complex','[0:a][1:a]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-15:TP=-1.5:LRA=9[a]','-map','[a]','-ar','48000','-ac','2','-c:a','pcm_s16le',str(mixpath)],check=True,timeout=90)
    m=measure(mixpath);report={**m,'music':None,'music_reason':'aucune piste licenciée sélectionnée','events':events,'voice_dominant':'mix à écouter','target_lufs':[-16,-14],'true_peak_target':-1}
    (out/'sound_design.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    return mixpath,report
