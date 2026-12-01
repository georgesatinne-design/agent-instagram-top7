"""Rendu d'un storyboard générique, sur la prise Kyutai validée.
Le manifeste de sujet contient les annotations; le moteur ne contient aucun personnage nommé."""
import argparse,hashlib,json,math,subprocess,wave
from pathlib import Path
from PIL import Image,ImageDraw,ImageOps
import reel_pilot as p
from reel_semantic_planner import align,plan,verify
ROOT=Path(__file__).resolve().parent
def assets_for(manifest):
    proofs=json.loads((ROOT/'anecdotes_state'/'preuves_photos'/(manifest['fact_id']+'.json')).read_text(encoding='utf8'))['photos']
    by_hash={x['sha256']:x for x in proofs if x.get('fact_id')==manifest['fact_id'] and x.get('illustration_IA') is False and x.get('pertinence') and x.get('url_commons')}
    rows=[];images={}
    for a in manifest['assets']:
        path=(ROOT/a['path']).resolve();digest=a['sha256']
        if not path.is_relative_to(ROOT) or digest not in by_hash or hashlib.sha256(path.read_bytes()).hexdigest()!=digest:raise ValueError('Archive non justifiée')
        proof=by_hash[digest]
        if not proof.get('licence','').lower().startswith(('domaine public','public domain','cc0')):raise ValueError('Licence archive non compatible')
        with Image.open(path) as src:im=ImageOps.exif_transpose(src).convert('RGB')
        if a['kind']=='character':
            im=p.ink_layer(p.crop(im,a['crop']))
            box=im.getchannel('A').point(lambda v:255 if v>75 else 0).getbbox()
            if box:im=im.crop(box)
        images[a['id']]=im;rows.append({**a,'verified':True,'notice':proof['url_commons'],'licence':proof['licence'],'author':proof.get('auteur'),'edition':proof.get('titre_commons'),'resolution':list(im.size)})
    return rows,images
def main(casting,out,manifest_path):
    out.mkdir(parents=True,exist_ok=True)
    manifest=json.loads(manifest_path.read_text(encoding='utf8'))
    from reel_manual import validate_brief,dossier,checklist,policy
    contract=validate_brief(manifest)
    from reel_motion_continuous import validate_hook,draw,cover
    hook=validate_hook(manifest)
    from reel_voice_native import prepare_voice
    if (casting/'storyboard.json').exists():
        old=json.loads((casting/'storyboard.json').read_text());voice=next((f for f in casting.glob('voice_take_*/voix.wav') if hashlib.sha256(f.read_bytes()).hexdigest()==old['voice_sha256']),None)
        if voice is None or [s['text'] for s in old['shots']]!=[b['text'] for b in manifest['beats']]:raise ValueError('Ancienne voix/scénario non identiques')
        audio=voice;audit=json.loads((voice.parent/'voice_audit.json').read_text())
    else:audio,audit=prepare_voice(manifest,casting,out)
    with wave.open(str(audio),'rb') as f:duration=f.getnframes()/f.getframerate()
    beats,coverage=align(manifest['beats'],audit['heard'],duration,1)
    assets,images=assets_for(manifest);shots=plan(beats,assets)
    review=verify(shots,assets);meta={a['id']:a for a in assets}
    if not shots[0]['assets']:raise ValueError('Accroche sans archive pertinente')
    for i,s in enumerate(shots):s['stage_start']=shots[i-1]['stage_start'] if i and s['transition']=='continue' else s['start']
    review['hook']=hook;review['engine']='MANUAL_9E_ART_V6_2';review['manual']=contract
    from shutil import copy2
    copy2(audio,out/'voice_original.wav')
    report=dossier(manifest,shots,assets,duration,audit,out)
    from reel_manual_audio import mix
    mixed,sound=mix(audio,shots,out)
    cover(shots[0],images,meta,hook,manifest['editorial']['cover_title']).save(out/'cover.jpg',quality=94)
    (out/'storyboard.json').write_text(json.dumps({'coverage':coverage,'quality':review,'shots':shots,'assets':assets,'voice_sha256':hashlib.sha256(audio.read_bytes()).hexdigest(),'publication':False},ensure_ascii=False,indent=2))
    # Preflight all discrete states plus animation endpoints, before encoding.
    for s in shots:
        marks={s['start'],max(s['start'],s['end']-1/p.FPS)}
        for at in [c['start'] for c in s['captions']]+[e['at'] for e in s.get('events',[])]+([s['action_at']] if 'action_at' in s else []):
            marks.update(min(s['end']-1/p.FPS,max(s['start'],at+d)) for d in (0,.12,.36))
        for sec in sorted(marks):draw(s,sec,images,meta,hook,s['stage_start'])
    n=math.ceil(duration*p.FPS);target=out/'reel.mp4'
    proc=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{p.W}x{p.H}','-r',str(p.FPS),'-i','pipe:0','-i',str(mixed),'-c:v','libx264','-preset','veryfast','-crf','17','-maxrate','18M','-bufsize','36M','-profile:v','high','-threads','2','-pix_fmt','yuv420p','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-c:a','aac','-ar','48000','-ac','2','-b:a','256k','-movflags','+faststart',str(target)],stdin=subprocess.PIPE)
    try:
        # Recompose every frame; no freeze when the captions do not change.
        for j in range(n):
            sec=j/p.FPS;s=next((s for s in reversed(shots) if s['start']<=sec),shots[0])
            proc.stdin.write(draw(s,sec,images,meta,hook,s['stage_start']).tobytes())
        proc.stdin.close()
        if proc.wait(timeout=120):raise RuntimeError('Encodage échoué')
    finally:
        if proc.poll() is None:proc.kill();proc.wait()
    from reel_quality import inspect
    quality=inspect(target,duration)
    (out/'quality.json').write_text(json.dumps(quality,indent=2))
    # Lightweight, faststart preview for phones, not a zip attachment.
    subprocess.run(['ffmpeg','-v','error','-y','-i',str(target),'-vf','scale=540:960','-c:v','libx264','-preset','fast','-crf','25','-c:a','aac','-b:a','96k','-movflags','+faststart',str(out/'mobile.mp4')],check=True)
    subprocess.run(['ffmpeg','-v','error','-y','-i',str(target),'-frames:v','1',str(out/'first_frame.jpg')],check=True)
    # Detect long holds on the encoded video, not on abstract timestamps.
    from reel_motion_qc import inspect_motion
    motion=inspect_motion(target,shots)
    (out/'motion_quality.json').write_text(json.dumps(motion,indent=2))
    from reel_manual_audio import measure
    sound['encoded_master']=measure(target)
    checklist(out,report,quality,motion,sound)
    print('MANUAL_REEL',review,duration,coverage,motion,sound['encoded_master'])
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--casting',type=Path,required=True);a.add_argument('--out',type=Path,required=True);a.add_argument('--manifest',type=Path,default=ROOT/'reel_storyboards/krazykat.json')
    x=a.parse_args();main(x.casting,x.out,x.manifest)
