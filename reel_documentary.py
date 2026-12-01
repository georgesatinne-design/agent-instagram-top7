"""Montage documentaire à partir des cases, sans personnages artificiellement animés.
Le manifeste prescrit des modes de réalisation réutilisables et leur justification.
Les coupes suivent la voix réelle, la preuve n'est pas remplacée par une infographie."""
import argparse,hashlib,json,math,subprocess,wave
from pathlib import Path
from PIL import Image,ImageDraw,ImageOps,ImageFont
import reel_pilot as p
from reel_manual import validate_brief,dossier,checklist,need
from reel_semantic_render import assets_for
from reel_semantic_planner import align
from reel_motion_continuous import validate_hook,text_layout
from reel_manual_audio import mix,measure
from reel_quality import inspect
from reel_motion_qc import inspect_motion
ROOT=Path(__file__).resolve().parent
MODES={'proof_hook','contrast','document','detail','translation','reveal','ending','comparison'}
SAFE=(80,270,890,1250)
def validate_direction(m):
    validate_brief(m);validate_hook(m)
    catalog={a['id']:a for a in m['assets']}
    for b in m['beats']:
        v=b['visual'];a=catalog[v['asset']]
        need(v['mode'] in MODES and a['kind']=='archive' and set(b['subjects'])<=set(a['subjects']),'Document hors sujet')
        for crop in [v.get('crop'),v.get('highlight')]:
            if crop is not None:need(len(crop)==4 and 0<=crop[0]<crop[2]<=1 and 0<=crop[1]<crop[3]<=1,'Crop invalide')
        need(not v.get('highlight') or v.get('word')==b.get('action_word'),'Annotation sans synchronisation')
        if v['mode']=='translation':need(bool(v['translation']),'Traduction manquante')
        if v['mode']=='comparison':
            c=v['comparison'];ids=c['assets']
            need(len(ids)==2 and len(set(ids))==2 and v['asset'] in ids and len(c['labels'])==2 and all(isinstance(x,str) and x.strip() for x in c['labels']) and bool(c.get('reason')),'Comparaison incomplète')
            need(all(aid in catalog and catalog[aid]['kind']=='archive' and b.get('claim_id') in catalog[aid].get('claim_ids',[]) for aid in ids),'Comparaison non reliée à l’assertion')
            need(catalog[ids[0]]['sha256']!=catalog[ids[1]]['sha256'],'Documents identiques')
    return m
def txt(im,text,y,size=75,fg=p.CREAM,x=485,width=780,max_lines=2,*,audit=None,kind='editorial'):
    if not text:return
    d=ImageDraw.Draw(im);f,lines=text_layout(d,text,width,size,38,max_lines)
    for i,line in enumerate(lines):
        xy=(x,y+i*int(f.size*1.10));box=d.textbbox(xy,line,font=f,anchor='mm')
        need(box[0]>=80 and box[2]<=890 and box[1]>=270 and box[3]<=1250,'Texte hors zone: '+text)
        d.text(xy,line,font=f,fill=fg,anchor='mm')
        if audit is not None:audit['text'].append({'text':line,'box':list(box),'font_px':f.size,'kind':kind})
def panel(im,art,box,framed=True):
    # Image originale, aucune interpolation de mouvement ni déformation.
    x,y,w,h=box;tile=ImageOps.contain(art,(w,h),Image.Resampling.LANCZOS)
    px=x+(w-tile.width)//2;py=y+(h-tile.height)//2
    if framed:ImageDraw.Draw(im).rectangle((px-4,py-4,px+tile.width+4,py+tile.height+4),fill=p.INK)
    im.paste(tile,(px,py))
    return px,py,tile.width,tile.height
def overlay(im,rect,crop,progress):
    x,y,w,h=rect;a,b,c,d=crop
    box=(x+a*w,y+b*h,x+c*w,y+d*h)
    layer=Image.new('RGBA',im.size,(0,0,0,0));dr=ImageDraw.Draw(layer)
    # One single outline, not masking the original text.
    dr.rounded_rectangle(box,radius=12,outline=(255,222,50,int(255*progress)),width=12)
    im.alpha_composite(layer)
def cap(im,text,audit=None):
    if not text:return
    d=ImageDraw.Draw(im);f,lines=text_layout(d,text,750,58,50,2)
    h=int(f.size*1.16);top=1220-2*h
    d.rounded_rectangle((80,top-12,890,1240),radius=15,fill=p.INK)
    if audit is not None:audit['masks'].append({'kind':'subtitle_background','box':[80,top-12,890,1240]})
    for i,line in enumerate(lines):txt(im,line,top+h/2+i*h+(2-len(lines))*h/2,f.size,audit=audit,kind='subtitle')
def draw(s,sec,images,hook,cover=False,*,audit=None):
    v=s['visual'];mode=v['mode'];art=images[v['asset']];crop=v.get('crop')
    piece=p.crop(art,crop) if crop else art
    im=Image.new('RGBA',(1080,1920),p.INK);d=ImageDraw.Draw(im)
    if audit is not None:
        audit.update({'mode':mode,'point_focal':s.get('focal'),'text':[],'panels':[],'masks':[]})
    compact=s.get('layout_variant')=='compact'
    def put_text(*args,**kwargs):
        if compact and len(args)>=3:args=(*args[:2],max(38,int(args[2]*.85)),*args[3:])
        return txt(im,*args,audit=audit,**kwargs)
    def put_panel(image,box,framed=True,*,aid=None,source_crop=None):
        if compact:
            x,y,w,h=box;dx,dy=round(w*.06),round(h*.06);box=(x+dx,y+dy,w-2*dx,h-2*dy)
        rect=panel(im,image,box,framed)
        if audit is not None:
            from reel_visual_geometry import panel_record
            audit['panels'].append(panel_record(aid or v['asset'],image.size,rect,source_crop))
        return rect
    # Three distinct mise-en-scènes: archive, contrast, close reading. Brand is subordinate.
    if mode=='proof_hook':
        # The real transaction is the first visual, not an isolated icon.
        d.rectangle((0,0,1080,1920),fill=p.CREAM)
        d.rectangle((0,0,1080,555),fill=p.INK)
        put_panel(piece,(80,565,810,500),False,source_crop=crop)
        put_text(hook['format'],300,44,p.YELLOW)
        put_text(hook['subject'].upper(),385,105,p.CREAM,max_lines=1)
        put_text(hook['benefit'],465,58,p.CREAM)
        d.rectangle((0,1260,1080,1350),fill=p.YELLOW)
    elif mode=='contrast':
        # Real duo first, then the interpretive graphic. No counterfeit dialogue.
        d.rectangle((0,0,1080,1920),fill=p.CREAM)
        put_panel(piece,(80,445,810,350),False,source_crop=crop)
        put_text(v['headline'],335,76,p.INK)
        # Any interpretive pictogram must be explicitly specified for this subject.
        if v.get('symbolic_contrast')=='brick_heart':
            p.brick_symbol(im,280,900,1.3)
            d.text((485,900),'≠',font=p.font(80),fill=p.INK,anchor='mm')
            d.ellipse((605,840,705,940),fill='#A62E58');d.ellipse((685,840,785,940),fill='#A62E58')
            d.polygon(((605,895),(785,895),(695,1005)),fill='#A62E58')
            put_text("LE PARADOXE",1035,46,p.INK)
        elif v.get('translation'):
            put_text(v['translation'],1035,46,p.INK)
    elif mode=='document':
        # Wide view for orientation; no manufactured newspaper or source.
        d.rectangle((0,0,1080,1920),fill=p.CREAM)
        put_panel(art,(80,460,810,490 if v['translation'] else 550))
        put_text(v['headline'],320,70,p.INK)
        put_text(v['translation'],980,42,p.INK)
    elif mode=='detail':
        d.rectangle((0,0,1080,1920),fill=p.YELLOW)
        rect=put_panel(piece,(80,460,810,550),False,source_crop=crop)
        put_text(v['headline'],320,75,p.INK)
        if v.get('highlight') and s.get('action_at') is not None and sec>=s['action_at']:
            overlay(im,rect,v['highlight'],p.smooth((sec-s['action_at'])/.24))
            if audit is not None:audit['panels'][-1]['annotation']=v['highlight']
    elif mode=='translation':
        # Subtitle and translation separated: translation is editorial, not a modified speech bubble.
        d.rectangle((0,0,1080,1920),fill=p.CREAM)
        put_panel(piece,(80,445,810,475),False,source_crop=crop)
        put_text(v['headline'],335,70,p.INK)
        d.rectangle((0,950,1080,1060),fill=p.INK)
        if audit is not None:audit['masks'].append({'kind':'translation_background','box':[0,950,1080,1060]})
        put_text(v['translation'],978,42,p.CREAM)
    elif mode=='reveal':
        d.rectangle((0,0,1080,1920),fill=p.CREAM)
        # Last panel arrives when the speaker invites the viewer to look; then stable.
        rect=put_panel(piece,(80,445,810,565),False,source_crop=crop)
        put_text(v['headline'],335,65,p.INK)
        if v.get('highlight') and s.get('action_at') is not None and sec>=s['action_at']:
            overlay(im,rect,v['highlight'],p.smooth((sec-s['action_at'])/.25))
            if audit is not None:audit['panels'][-1]['annotation']=v['highlight']
    elif mode=='comparison':
        # Two originals, same display bounds, no forced alignment or deformation.
        c=v['comparison']
        d.rectangle((0,0,1080,1920),fill=p.CREAM)
        put_text(v['headline'],335,68,p.INK)
        for aid,label,box,x in zip(c['assets'],c['labels'],[(80,445,385,485),(505,445,385,485)],[272,697]):
            put_panel(images[aid],box,aid=aid)
            # Allow two lines before shrinking: preserve readable labels and the subtitle band.
            put_text(label,965,43,p.INK,x=x,width=330,max_lines=2)
    elif mode=='ending':
        d.rectangle((0,0,1080,1920),fill=p.YELLOW)
        put_panel(piece,(90,445,790,505),source_crop=crop)
        put_text(v['headline'],335,65,p.INK)
        put_text(hook['subject'].upper(),980,42,p.INK)
    if not cover:
        c=next((x['text'] for x in reversed(s['captions']) if x['start']<=sec),'')
        cap(im,c,audit)
    # Signature is placed outside content, never a logo-only shot.
    d=ImageDraw.Draw(im);d.text((860,1315),'Illyadera',font=p.font(40,True),fill=p.INK,anchor='rm')
    return im.convert('RGB')
def preflight(m,images,out):
    """Produce actual composed frames before costly synthesis; no fake timestamps."""
    out.mkdir(parents=True,exist_ok=True)
    from reel_visual_geometry import summarize
    thumb=[];geometry=[]
    for i,b in enumerate(m['beats']):
        shot={**b,'captions':[]};audit={}
        frame=draw(shot,0,images,m['hook'],audit=audit)
        geometry.append({'plan':i+1,**summarize(audit)})
        frame.save(out/f'plan_{i+1:02}.jpg',quality=92)
        thumb.append(ImageOps.contain(frame,(270,480)))
    grid=Image.new('RGB',(810,480*math.ceil(len(thumb)/3)),p.INK)
    for i,im in enumerate(thumb):grid.paste(im,((i%3)*270,(i//3)*480))
    grid.save(out/'storyboard_preview.jpg',quality=92)
    (out/'visual_geometry_target.json').write_text(json.dumps({'plans':geometry,'publication_allowed':False,'scope':'mesures géométriques de compositions sans sous-titres; pas de reconnaissance du contenu'},ensure_ascii=False,indent=2),encoding='utf8')
    h={**m['hook'],'benefit':m['editorial']['cover_title']}
    draw({**m['beats'][0],'captions':[]},0,images,h,True).save(out/'cover.jpg',quality=94)
    (out/'preview_status.json').write_text(json.dumps({'phase':'COMPOSITIONS_SEULEMENT','publication_allowed':False,'voice_measured':False,'human_review':False},indent=2))
def encode(shots,images,hook,mixed,target,duration,*,clean=False):
    from reel_preview_export import COLOR_FILTER
    n=math.ceil(duration*30)
    cmd=['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','1080x1920','-r','30','-i','pipe:0','-i',str(mixed),'-c:v','libx264','-preset','veryfast','-crf','17','-profile:v','high','-maxrate','18M','-bufsize','36M','-threads','2','-vf',COLOR_FILTER,'-pix_fmt','yuv420p','-color_range','tv','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-c:a','aac','-ar','48000','-ac','2','-b:a','256k','-movflags','+faststart+write_colr',str(target)]
    proc=subprocess.Popen(cmd,stdin=subprocess.PIPE);last=None;frame=None
    try:
        for j in range(n):
            t=j/30;s=next((s for s in reversed(shots) if s['start']<=t),shots[0])
            c='' if clean else next((x['text'] for x in reversed(s['captions']) if x['start']<=t),'')
            at=s.get('action_at');q=0 if at is None or t<at else min(10,1+int((t-at)*30))
            key=(s['start'],c,q)
            if key!=last:frame=draw(s,t,images,hook,clean).tobytes();last=key
            proc.stdin.write(frame)
        proc.stdin.close()
        if proc.wait(timeout=120):raise RuntimeError('Encodage échoué')
    finally:
        if proc.poll() is None:proc.kill();proc.wait()
    return n
def main(manifest_path,out):
    out.mkdir(parents=True,exist_ok=True)
    m=validate_direction(json.loads(manifest_path.read_text()))
    (out/'manifest_used.json').write_text(json.dumps(m,ensure_ascii=False,indent=2),encoding='utf8')
    from reel_editorial_decisions import write_report
    write_report(m,out)
    assets,images=assets_for(m)  # Verify originals before synthesis.
    from reel_visual_reading import apply_reading
    from reel_visual_revision import revise
    reading=apply_reading(m,images)
    (out/'visual_reading.json').write_text(json.dumps(reading,ensure_ascii=False,indent=2),encoding='utf8')
    m['beats'],revision=revise(m['beats'],images,m['hook'],draw)
    (out/'visual_revision_target.json').write_text(json.dumps(revision,ensure_ascii=False,indent=2),encoding='utf8')
    preflight(m,images,out)
    if revision['unresolved']:raise ValueError('Composition à reprendre avant voix : '+str(revision['unresolved']))
    (out/'manifest_used.json').write_text(json.dumps(m,ensure_ascii=False,indent=2),encoding='utf8')
    from reel_editorial_review import review_manifest, hook_contact_sheet
    review=review_manifest(m)
    (out/'editorial_self_review.json').write_text(json.dumps(review,ensure_ascii=False,indent=2),encoding='utf8')
    hook_contact_sheet(m,images,out,draw)
    if review['blocking']:raise ValueError('Révision éditoriale nécessaire : '+str(review['blocking']))
    from reel_voice_native import prepare_voice
    voice,audit=prepare_voice(m,out,out)
    with wave.open(str(voice),'rb') as f:duration=f.getnframes()/f.getframerate()
    shots,coverage=align(m['beats'],audit['heard'],duration,1)
    shots,revision=revise(shots,images,m['hook'],draw)
    (out/'visual_revision_measured.json').write_text(json.dumps(revision,ensure_ascii=False,indent=2),encoding='utf8')
    if revision['unresolved']:raise ValueError('Composition à reprendre avant encodage : '+str(revision['unresolved']))
    write_report(m,out,shots)
    for s in shots:
        v=s['visual']
        s.update(template=v['mode'],assets=v['comparison']['assets'] if v['mode']=='comparison' else [v['asset']],transition='cut',reason=s['justification'],events=s.get('events',[]))
    report=dossier(m,shots,assets,duration,audit,out)
    from reel_manual_trace import trace
    trace(out,'brief',['production_dossier.json','captions.srt','description.txt','attention_target.json','attention_measured.json'])
    # Detailed reproducible composition, not just a generic template name.
    (out/'direction.json').write_text(json.dumps({'manual_sections':[18,26,39,43,47,49,54,124,127,128,138,142,143,144,145],'shots':shots,'voice_sha256':hashlib.sha256(voice.read_bytes()).hexdigest(),'publication':False},ensure_ascii=False,indent=2))
    mixed,sound=mix(voice,shots,out)
    from shutil import copy2
    copy2(voice,out/'voice_original.wav')
    (out/'voice_audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf8')
    # Measure every discrete caption state and the active annotation.
    from reel_visual_geometry import summarize
    geometry=[]
    for i,s in enumerate(shots):
        for t in sorted(set([s['start']]+[c['start'] for c in s['captions']]+([s['action_at']+.1] if 'action_at' in s else []))):
            sec=min(t,s['end']-.001);audit={}
            draw(s,sec,images,m['hook'],audit=audit)
            geometry.append({'plan':i+1,'second':sec,**summarize(audit)})
    (out/'visual_geometry_measured.json').write_text(json.dumps({'states':geometry,'publication_allowed':False,'scope':'géométrie aux états composés, non jugement visuel humain'},ensure_ascii=False,indent=2),encoding='utf8')
    target=out/'reel.mp4'
    n=encode(shots,images,m['hook'],mixed,target,duration)
    technical=inspect(target,duration)
    motion=inspect_motion(target,shots)
    sound['encoded_master']=measure(target)
    from reel_preview_export import export_contract
    export=export_contract(target)
    clean=out/'master_without_captions.mp4'
    encode(shots,images,m['hook'],mixed,clean,duration,clean=True)
    export_contract(clean)
    (out/'export_contract.json').write_text(json.dumps(export,indent=2))
    checklist(out,report,technical,motion,sound)
    subprocess.run(['ffmpeg','-v','error','-y','-i',str(target),'-vf','scale=540:960','-c:v','libx264','-crf','23','-c:a','aac','-b:a','128k','-movflags','+faststart',str(out/'mobile.mp4')],check=True)
    subprocess.run(['ffmpeg','-v','error','-y','-i',str(target),'-frames:v','1',str(out/'first_frame.jpg')],check=True)
    subprocess.run(['ffmpeg','-v','error','-y','-i',str(target),'-vf',f'select=eq(n\\,{n-1})','-frames:v','1',str(out/'last_frame.jpg')],check=True)
    # Review sheet extracted from actual final video at the beginning/middle of each unit.
    thumbs=[]
    for i,s in enumerate(shots):
        t=s['start']+(s['end']-s['start'])*.60
        f=out/f'frame_{i:02}.jpg'
        subprocess.run(['ffmpeg','-v','error','-y','-ss',str(t),'-i',str(target),'-frames:v','1','-vf','scale=270:480',str(f)],check=True)
        with Image.open(f) as im:thumbs.append(im.copy())
    grid=Image.new('RGB',(270*3,480*math.ceil(len(thumbs)/3)),p.INK)
    for i,im in enumerate(thumbs):grid.paste(im,((i%3)*270,(i//3)*480))
    grid.save(out/'review.jpg',quality=90)
    trace(out,'rendered',['production_dossier.json','captions.srt','description.txt','direction.json','cover.jpg','validation_manual.json','reel.mp4','mobile.mp4','first_frame.jpg','review.jpg','attention_target.json','attention_measured.json','master_without_captions.mp4','voice_original.wav','mix.wav','sfx.wav','last_frame.jpg','export_contract.json','storyboard_preview.jpg','editorial_self_review.json','hook_candidates.json','hook_contact_sheet.jpg','visual_geometry_target.json','visual_geometry_measured.json','manifest_used.json','voice_audit.json','voice_comparison.json','visual_reading.json','visual_revision_target.json','visual_revision_measured.json'])
    (out/'preview_status.json').write_text(json.dumps({'phase':'RENDU_TECHNIQUE','publication_allowed':False,'voice_measured':True,'human_review':False},indent=2))
    print('DOCUMENTARY_REEL',duration,coverage,technical,motion,sound['encoded_master'])
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--manifest',type=Path,required=True);a.add_argument('--out',type=Path,required=True);x=a.parse_args();main(x.manifest,x.out)
