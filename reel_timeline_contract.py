"""Compile a documented edit into measured tracks. No subject-specific story rules.

Clip boundaries reference the measured start/end, action or named speech events.
A missing anchor is an error, not permission to invent a time. Regions are
annotated by the editorial dossier; the compiler is not a vision model.
"""
import math
from reel_manual import need
MODES={'close','wide','row','turn','compare','grid','end'}
SFX={'page_turn','soft_impact','reveal_tick'}

def at(shot,ref):
    if isinstance(ref,str):ref={'anchor':ref}
    anchor=ref['anchor'];offset=ref.get('offset',0)
    need(type(offset) in (int,float) and math.isfinite(offset),'Décalage invalide')
    if anchor=='start':t=shot['start']
    elif anchor=='end':t=shot['end']
    elif anchor=='action':t=shot.get('action_at')
    else:
        matches=[e['at'] for e in shot.get('events',[]) if e.get('kind')==anchor]
        need(len(matches)==1,'Ancre absente ou ambiguë : '+anchor)
        t=matches[0]
    need(type(t) in (int,float) and math.isfinite(t),'Ancre non mesurée')
    t+=offset
    need(shot['start']-.001<=t<=shot['end']+.001,'Ancre hors séquence')
    return t

def compile_tracks(manifest,shots):
    need(bool(shots),'Aucune unité narrative')
    assets={a['id']:a for a in manifest['assets']}
    regions=manifest['regions']
    video=[];captions=[];sound=[]
    for shot in shots:
        specs=shot.get('edit')
        need(isinstance(specs,list) and specs,'Découpage non renseigné')
        prior=shot['start']
        for spec in specs:
            a,b=at(shot,spec['from']),at(shot,spec['to'])
            need(abs(a-prior)<.002,'Trou ou chevauchement de montage')
            need(b>=a,'Clip inversé')
            prior=b
            if b-a<.08:
                need(spec.get('optional') is True,'Clip indispensable trop court')
                # A negligible boundary may be absorbed by the next clip only.
                if video and abs(video[-1]['end']-a)<.002:video[-1]['end']=b
                elif b>a:raise ValueError('Premier clip trop court')
                continue
            aid=spec['asset'];region=spec['region'];mode=spec['mode']
            need(aid in assets and region in regions and mode in MODES,'Ressource ou technique inconnue')
            need(assets[aid].get('sha256') and assets[aid].get('kind')=='archive','Archive non documentée')
            need(isinstance(spec.get('purpose'),str) and spec['purpose'].strip(),'Intention absente')
            angle=spec.get('angle',0)
            need(angle in (0,180),'Orientation non autorisée')
            clip={'start':a,'end':b,'asset':aid,'region':region,'mode':mode,'angle':angle,'purpose':spec['purpose'],
                  'keyframes':[],'source':assets[aid]['sha256'],'beat':shot['role']}
            if mode=='turn':
                need(b-a>=.3 and spec.get('end_angle') in (0,180) and spec['end_angle']!=angle,'Rotation non justifiée')
                clip['keyframes']=[{'at':a,'angle':angle},{'at':b,'angle':spec['end_angle']}]
            if mode=='grid':
                grid=spec.get('regions',[])
                need(2<=len(grid)<=8 and len(set(grid))==len(grid) and set(grid)<=set(regions),'Grille non documentée')
                clip['regions']=grid
            if spec.get('camera_from'):
                origin=spec['camera_from'];span=spec.get('camera_seconds',.8)
                need(mode in ('wide','row','close') and origin in regions and origin!=region,'Trajectoire non documentée')
                need(type(span) in (float,int) and math.isfinite(span) and .25<=span<=2,'Durée caméra invalide')
                if b-a>=.25:
                    clip['camera_from']=origin;clip['camera_seconds']=min(span,b-a)
                else:
                    # Keep the identical proof and anchor; use a motivated cut instead.
                    clip['repair']={'reason':'Trajectoire trop courte','alternative':'Coupe vers la même région','original_seconds':span}
            if spec.get('label'):clip['label']=spec['label']
            video.append(clip)
        need(abs(prior-shot['end'])<.002,'Fin de séquence non couverte')
        for i,c in enumerate(shot.get('captions',[])):
            end=shot['captions'][i+1]['start'] if i+1<len(shot['captions']) else shot['end']
            need(shot['start']-.002<=c['start']<end<=shot['end']+.002,'Sous-titre hors séquence')
            captions.append({'start':c['start'],'end':end,'text':c['text']})
        for s in shot.get('sound_edit',[]):
            need(s['kind'] in SFX and s.get('purpose'),'Événement sonore non motivé')
            sound.append({'at':at(shot,s['at']),'kind':s['kind'],'purpose':s['purpose']})
    need(video and abs(video[0]['start'])<.002 and abs(video[-1]['end']-shots[-1]['end'])<.002,'Durée non couverte')
    for a,b in zip(video,video[1:]):need(abs(a['end']-b['start'])<.002,'Raccord discontinu')
    return {'video':video,'captions':captions,'sound_events':sound,'voice':{'start':0,'end':shots[-1]['end']},'publication_allowed':False,'artistic_validated':False,'basis':'mesuré si les ancres proviennent de la voix; cible sinon'}
