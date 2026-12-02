"""Generic documentary renderer for model-authored plans. Source pixels only.
Speech establishes real event timings; no subject-specific templates or fixed title cards.
"""
import argparse,math,json,subprocess,wave
from pathlib import Path
from difflib import SequenceMatcher
from PIL import Image,ImageDraw,ImageOps
import numpy as np
from reel_manual import need,write_srt
from reel_recovery import atomic,Recovery,sha
from reel_creative_v2 import validate_plan,region
from reel_semantic_render import assets_for
from reel_semantic_planner import align
from reel_voice_native import recognize
from reel_voice_language import tokens,spoken_dates
from reel_preview_export import COLOR_FILTER,export_contract
from reel_quality import inspect
from reel_film_grammar import label,smooth
from reel_manual_audio import mix,measure
from reel_information_graphics import resolve_graphic,emphasis,second_proof,graphic_events,graphic_times,sequence,focus
PAPER='#eee6d4';DARK='#211c19'
def annotated_beats(plan):
    result=[]
    for b in plan['beats']:
        events=[{'word':s['anchor'],'kind':f'clip_{i}'} for i,s in enumerate(b['shots']) if i]
        for i,s in enumerate(b['shots']):
            events.extend(graphic_events(s,i))
            if s.get('sound_anchor','start')!='start':events.append({'word':s['sound_anchor'],'kind':f'sound_{i}'})
        result.append({**b,'visual_events':events})
    return result
def timeline(brief,shots):
    clips=[];audio=[]
    for b in shots:
        times=[b['start']]+[next(e['at'] for e in b['events'] if e['kind']==f'clip_{i}') for i in range(1,len(b['shots']))]+[b['end']]
        need(all(z-a>=.15 for a,z in zip(times,times[1:])),'Clip trop court ou ancres désordonnées')
        for i,s in enumerate(b['shots']):
            c={**s,'start':times[i],'end':times[i+1],'beat':b['role'],'asset':brief['regions'][s['region']]['asset']}
            c['graphic']=resolve_graphic(s,b['events'],i,times[i],times[i+1])
            clips.append(c)
            if s.get('sound','none')!='none':
                at=times[i] if s.get('sound_anchor','start')=='start' else next(e['at'] for e in b['events'] if e['kind']==f'sound_{i}')
                need(times[i]<=at<times[i+1],'Son hors plan')
                audio.append({'sound':s['sound'],'action_at':at,'purpose':s['why']})
    for a,b in zip(clips,clips[1:]):need(abs(a['end']-b['start'])<.002,'Montage discontinu')
    return clips,audio
def fit(im,art,box):
    x,y,w,h=box;tile=ImageOps.contain(art,(w,h),Image.Resampling.LANCZOS);left=x+(w-tile.width)//2;top=y+(h-tile.height)//2
    im.paste(tile,(left,top));return (left,top,left+tile.width,top+tile.height)
def draw(brief,images,clip,caption,t):
    # Stage follows the paper; no permanent border or repeated headline.
    im=Image.new('RGB',(1080,1920),PAPER)
    r=brief['regions'][clip['region']];original=images[r['asset']];box=list(r['box'])
    u=smooth((t-clip['start'])/min(1.2,max(.15,clip['end']-clip['start'])))
    mode=clip['move']
    if mode=='pan':
        other=brief['regions'][clip['other_region']]['box']
        box=[a+(b-a)*u for a,b in zip(other,box)]
    elif mode in ('push','pull'):
        # The region is proof. A small context-to-proof transition never cuts inside it.
        q=(1-u if mode=='push' else u)*.10
        w=box[2]-box[0];h=box[3]-box[1]
        box=[max(0,box[0]-w*q),max(0,box[1]-h*q),min(1,box[2]+w*q),min(1,box[3]+h*q)]
    art=region(original,box)
    graphic=clip.get('graphic')
    if mode=='rotate':
        angle=180*u
        art=art.rotate(angle,Image.Resampling.BICUBIC,expand=True,fillcolor=PAPER)
    if graphic and graphic['kind']=='scene':
        from reel_motion_scene import render_scene
        sub=brief['regions'][graphic['target_region']]
        render_scene(im,art,region(images[sub['asset']],sub['box']),graphic,t)
    elif mode=='compare':
        other=brief['regions'][clip['other_region']]
        emphasized=graphic and graphic['kind']=='emphasis'
        fit(im,region(images[other['asset']],other['box']),(15,405 if emphasized else 270,1000,245 if emphasized else 380))
        second_proof(im,art,fit,(15,670,1000,420),graphic if graphic and graphic['kind']=='second_proof' else None,t)
    else:
        construction=graphic and graphic['kind']=='sequence'
        rect=fit(im,art,(80,270,810,555) if construction else (12,405 if graphic and graphic['kind']=='emphasis' else 260,1030,705 if graphic and graphic['kind']=='emphasis' else 850))
        if graphic and graphic['kind']=='focus':focus(im,graphic,t,r['box'],brief['regions'][graphic['target_region']]['box'],rect)
    emphasis(im,graphic,t)
    sequence(im,graphic,t)
    if caption:label(im,caption,1140,58,color='white',caption=True,width=760)
    return im
def voice(brief,plan,out,*,reuse=None):
    from reel_voice_checkpoint import recover_voice
    if reuse:
        recovered=recover_voice(brief,plan,Path(reuse),out)
        if recovered:return recovered
    import torch,soundfile as sf
    from qwen_tts import Qwen3TTSModel
    torch.set_num_threads(4)
    model=Qwen3TTSModel.from_pretrained('Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign',device_map='cpu',dtype=torch.float32,attn_implementation='sdpa')
    beats=annotated_beats(plan);script=' '.join(b['text'] for b in beats);expected=tokens(script);rows=[]
    directions=[plan['voice_direction'],'Français natif, naturel, complice, curieux, rythme vivant, phrases respirées, aucun ton publicitaire. '+plan['voice_direction'],plan['voice_direction']]
    for i,direction in enumerate(directions):
        folder=out/f'voice_{i+1}';folder.mkdir(exist_ok=True)
        try:
            checkpoint=Recovery(folder)
            def synth():
                torch.manual_seed(427+i*41)
                text=spoken_dates(script)
                if i==0:
                    waves,sr=model.generate_voice_design(text=text,language='French',instruct=direction,max_new_tokens=4096)
                    sf.write(folder/'raw.wav',np.asarray(waves[0]).reshape(-1),sr)
                elif i==2:
                    from reel_voice_segments import repair_segments
                    repair_segments(model,beats,direction,folder)
                else:
                    parts=[' '.join(b['text'] for b in beats[:len(beats)//2]),' '.join(b['text'] for b in beats[len(beats)//2:])]
                    segments=[];rate=None
                    for part in parts:
                        torch.manual_seed(468)
                        waves,sr=model.generate_voice_design(text=spoken_dates(part),language='French',instruct=direction,max_new_tokens=3072)
                        need(rate is None or sr==rate,'Fréquences vocales incompatibles')
                        rate=sr;segments.append(np.asarray(waves[0]).reshape(-1))
                    sf.write(folder/'raw.wav',np.concatenate([segments[0],np.zeros(round(rate*.12)),segments[1]]),rate)
            checkpoint.run('synthesis',{'script':script,'direction':direction,'seed':427+i*41,'code':sha(Path(__file__))},['raw.wav'],[('voice_design',synth)])
            target=folder/'voice.wav'
            subprocess.run(['ffmpeg','-v','error','-y','-i',str(folder/'raw.wav'),'-af','highpass=f=65,loudnorm=I=-16:TP=-2:LRA=9','-ar','48000','-ac','1','-c:a','pcm_s16le',str(target)],check=True,timeout=90)
            heard=recognize(target);duration=sf.info(str(target)).duration
            observed=tokens(' '.join(w['word'] for w in heard))
            coverage=sum(x.size for x in SequenceMatcher(None,expected,observed,autojunk=False).get_matching_blocks())/len(expected)
            row={'candidate':i+1,'coverage':coverage,'duration_s':duration,'heard':heard,'direction':direction,'naturalness':'A_ECOUTER','voice_sha256':sha(target),'script':script}
            atomic(folder/'voice_audit.json',row)
            need(coverage>=.90 and heard and observed[:3]==expected[:3] and heard[0]['start']<=.35,'Diction ou ouverture à corriger')
            shots,alignment=align(beats,heard,duration,1)
            need(alignment>=.90,'Alignement insuffisant')
            timeline(brief,shots)
            return target,shots,duration,row
        except (ValueError,RuntimeError,OSError,subprocess.SubprocessError) as exc:
            rows.append({'candidate':i+1,'reason':str(exc)})
            atomic(out/'voice_failures.json',rows)
    raise ValueError('Aucune voix admissible; pistes conservées')
def frame_state(clips,shots,t,clean=False):
    c=next((x for x in reversed(clips) if x['start']<=t),clips[0])
    b=next((x for x in reversed(shots) if x['start']<=t),shots[0])
    text='' if clean else next((x['text'] for x in reversed(b['captions']) if x['start']<=t),'')
    g=c.get('graphic');motion=None
    if c['move']!='hold' and c['move']!='compare':motion=round(smooth((t-c['start'])/min(1.2,max(.15,c['end']-c['start']))),7)
    graphics=[]
    if g:
        if g['kind']=='sequence':graphics=[(t>=x['at'],round(smooth((t-x['at'])/.24),7)) for x in g['steps']]
        elif g['kind']=='scene':graphics=[(t>=g['at'],round(smooth((t-g['at'])/.32),7)),(t>=g['text_at'],round(smooth((t-g['text_at'])/.2),7))]
        else:graphics=[(t>=g['at'],round(smooth((t-g['at'])/.24),7))]
    return c,text,(c['start'],text,motion,tuple(graphics))

def frame_at(brief,images,clips,shots,t,clean=False):
    c,text,_=frame_state(clips,shots,t,clean)
    return draw(brief,images,c,text,t)
def encode(brief,images,clips,shots,mixed,target,duration,*,clean=False,preset='veryfast'):
    cmd=['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','1080x1920','-r','30','-i','pipe:0','-i',str(mixed),'-vf',COLOR_FILTER,'-c:v','libx264','-preset',preset,'-crf','18','-profile:v','high','-threads','2','-pix_fmt','yuv420p','-color_range','tv','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-c:a','aac','-ar','48000','-ac','2','-b:a','256k','-movflags','+faststart+write_colr',str(target)]
    proc=subprocess.Popen(cmd,stdin=subprocess.PIPE)
    try:
        key=None;pixels=None;rendered=0;total=math.ceil(duration*30)
        for i in range(total):
            t=i/30;c,text,state=frame_state(clips,shots,t,clean)
            if key!=state:
                pixels=draw(brief,images,c,text,t).tobytes();key=state;rendered+=1
            proc.stdin.write(pixels)
        print('FRAME_CACHE',target.name,rendered,total)
        proc.stdin.close()
        if proc.wait(timeout=180):raise RuntimeError('Encodage échoué')
    finally:
        if proc.poll() is None:proc.kill();proc.wait()
def sheet(brief,images,clips,shots,out):
    n=len(clips);im=Image.new('RGB',(810,480*math.ceil(n/3)),DARK)
    for i,c in enumerate(clips):
        t=(c['start']+c['end'])/2
        im.paste(frame_at(brief,images,clips,shots,t).resize((270,480)),(i%3*270,i//3*480))
    im.save(out/'compositions.jpg',quality=90)
def main():
    a=argparse.ArgumentParser();a.add_argument('--plan',type=Path,required=True);a.add_argument('--out',type=Path,required=True);a.add_argument('--reuse',type=Path);x=a.parse_args()
    out=x.out;out.mkdir(parents=True,exist_ok=True)
    data=json.loads(x.plan.read_text());brief=data['brief'];plan=validate_plan(brief,data['plan'])
    _,images=assets_for(brief)
    source,shots,duration,voice_report=voice(brief,plan,out,reuse=x.reuse)
    render_film(data,images,source,shots,duration,voice_report,out)

def render_film(data,images,source,shots,duration,voice_report,out):
    brief=data['brief'];out.mkdir(parents=True,exist_ok=True)
    clips,events=timeline(brief,shots)
    need(all(' '.join(c['text'] for c in b['captions'])==b['text'] for b in shots),'Sous-titres incomplets')
    atomic(out/'timeline.json',{'clips':clips,'shots':shots,'voice':voice_report,'voice_path':str(Path(source).resolve().relative_to(out.resolve())) if Path(source).resolve().is_relative_to(out.resolve()) else None,'voice_sha256':sha(source),'publication_allowed':False})
    sheet(brief,images,clips,shots,out)
    # Check every caption state before full encoding.
    for b in shots:
        for c in b['captions']:frame_at(brief,images,clips,shots,c['start'])
    for c in clips:
        for at in graphic_times(c.get('graphic')):
            for sec in (max(c['start'],at-.05),at,min(c['end']-.001,at+.24)):
                frame_at(brief,images,clips,shots,sec)
    checkpoint=Recovery(out)
    code={p.name:sha(p) for p in Path(__file__).parent.glob('reel_*.py')}
    checkpoint.run('mix',{'voice':sha(source),'events':events,'audio_code':code.get('reel_manual_audio.py')},['mix.wav','sfx.wav','sound_design.json'],[('mix',lambda:mix(source,events,out))])
    mixed=out/'mix.wav'
    write_srt(shots,out/'captions.srt')
    def render(preset,clean=False):
        target=out/('master_clean.mp4' if clean else 'reel_a_evaluer.mp4')
        tmp=out/'encoding_attempt.mp4'
        encode(brief,images,clips,shots,mixed,tmp,duration,clean=clean,preset=preset)
        inspect(tmp,duration);export_contract(tmp)
        level=measure(tmp)
        need(-16<=level['integrated_lufs']<=-14 and level['true_peak_dbtp']<=-1,'Niveau sonore final hors contrat')
        tmp.replace(target)
    inp={'plan':data,'voice':sha(source),'mix':sha(mixed),'renderer':code}
    checkpoint.run('master',inp,['reel_a_evaluer.mp4'],[('veryfast',lambda:render('veryfast')),('fast',lambda:render('fast'))],validate=lambda:export_contract(out/'reel_a_evaluer.mp4'))
    checkpoint.run('clean',inp,['master_clean.mp4'],[('veryfast',lambda:render('veryfast',True)),('fast',lambda:render('fast',True))],validate=lambda:export_contract(out/'master_clean.mp4'))
    level=measure(out/'reel_a_evaluer.mp4')
    need(-16<=level['integrated_lufs']<=-14 and level['true_peak_dbtp']<=-1,'Niveau sonore final hors contrat')
    frame_at(brief,images,clips,shots,0,True).save(out/'cover.jpg',quality=94)
    atomic(out/'technical_report.json',{'export':export_contract(out/'reel_a_evaluer.mp4'),'sound':level,'master_sha256':sha(out/'reel_a_evaluer.mp4'),'artistic_validated':False,'publication_allowed':False})
if __name__=='__main__':main()
