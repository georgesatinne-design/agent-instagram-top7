"""Montage par pistes et événements, laboratoire Verbeek.
B.4 : timeline mesurée, clips, keyframes, légendes, audio séparés.
Aucune illustration synthétique. Le montage reste une direction éditoriale annotée.
"""
from PIL import Image,ImageDraw
from reel_film_grammar import crop,place,label,smooth,PAPER,DARK
from reel_pilot import font,YELLOW
from reel_manual import need
import math,json
from pathlib import Path

def event(s,kind):
    return next(e['at'] for e in s.get('events',[]) if e['kind']==kind)

def make_timeline(m,shots):
    if any('edit' in s for s in shots):
        from reel_timeline_contract import compile_tracks
        return compile_tracks(m,shots)
    visual=[];captions=[];sound=[]
    def add(s,a,b,region,mode,purpose,angle=0,keys=None):
        if b-a<.08:return
        need(region in m['regions'],'Région inconnue')
        visual.append({'start':a,'end':b,'region':region,'mode':mode,'angle':angle,'purpose':purpose,
                       'keyframes':keys or [],'source':m['assets'][0]['sha256'],'beat':s['role']})
    for s in shots:
        a,b=s['start'],s['end'];role=s['role']
        if role=='hook':
            x=s['action_at'];z=x+.66
            add(s,a,x,'case','close','Identifier le monsieur.')
            add(s,x,z,'case','turn','Retourner réellement les pixels du dessin.',keys=[{'at':x,'angle':0},{'at':z,'angle':180}])
            add(s,z,b,'case','close','Laisser reconnaître le chiot.',180)
            sound.append({'at':x,'kind':'page_turn','purpose':'Accompagner le geste visible'})
        elif role=='context':
            x=event(s,'draws');y=event(s,'reading_order');z=event(s,'normal_reading')
            add(s,a,x,'page','wide','Situer la planche originale.')
            add(s,x,y,'row_top','row','Identifier la première rangée.')
            add(s,y,z,'page','grid','Révéler l’ordre des six cases.')
            add(s,z,b,'row_bottom','row','Terminer la première lecture.')
        elif role=='action':
            x=s['action_at'];z=x+.66;y=event(s,'same_drawings');q=event(s,'continuation')
            add(s,a,x,'page','wide','Retrouver la feuille avant le geste.')
            add(s,x,z,'page','turn','Inverser la planche originale.',keys=[{'at':x,'angle':0},{'at':z,'angle':180}])
            add(s,z,y,'page','wide','Montrer la page retournée.',180)
            add(s,y,q,'row_bottom','row','Les mêmes cases dans leur nouvel ordre.',180)
            add(s,q,b,'row_top','row','Suite de la lecture.',180)
            sound.append({'at':x,'kind':'page_turn','purpose':'Accompagner la rotation'})
        elif role=='reveal':
            x=event(s,'puppy');y=event(s,'same_proof')
            add(s,a,x,'case','close','Rappeler le vieux monsieur.')
            add(s,x,y,'case','close','Montrer la transformation.',180)
            add(s,y,b,'case','compare','Comparer les deux états du même dessin.')
            sound.append({'at':x,'kind':'reveal_tick','purpose':'Souligner la découverte'})
        elif role=='payoff':
            x=event(s,'six_drawings');y=event(s,'closing')
            add(s,a,x,'page','grid','Douze moments issus de cette feuille.',180)
            add(s,x,y,'page','grid','Six dessins d’origine.')
            add(s,y,b,'case','end','Retour sur le chiot, conclusion.',180)
        else:raise ValueError('Fonction narrative non prévue')
        for i,c in enumerate(s.get('captions',[])):
            captions.append({'start':c['start'],'end':s['captions'][i+1]['start'] if i+1<len(s['captions']) else b,'text':c['text']})
    # Explicitly verify continuity; no artificial filling of absent events.
    for i,c in enumerate(visual):
        need(c['end']>c['start'],'Clip invalide')
        if i:need(abs(c['start']-visual[i-1]['end'])<.081,'Trou ou chevauchement vidéo')
    need(abs(visual[0]['start'])<.001 and abs(visual[-1]['end']-shots[-1]['end'])<.081,'Couverture vidéo incomplète')
    return {'video':visual,'captions':captions,'sound_events':sound,'voice':{'start':0,'end':shots[-1]['end']},'publication_allowed':False,'artistic_validated':False}

def current(timeline,t):
    return next((c for c in reversed(timeline['video']) if c['start']<=t),timeline['video'][0])

def camera(c,t):
    if c['mode']=='turn':
        a,z=c['keyframes'];u=smooth((t-a['at'])/(z['at']-a['at']))
        return round(a['angle']+(z['angle']-a['angle'])*u,4)
    return c['angle']

def camera_region(m,c,t):
    target=m['regions'][c['region']]
    if not c.get('camera_from'):return target
    origin=m['regions'][c['camera_from']]
    u=smooth((t-c['start'])/c['camera_seconds'])
    return [a+(b-a)*u for a,b in zip(origin,target)]

def frame_key(timeline,t):
    c=current(timeline,t)
    sub=next((x['text'] for x in reversed(timeline['captions']) if x['start']<=t<x['end']),'')
    move=round(smooth((t-c['start'])/c['camera_seconds']),5) if c.get('camera_from') else None
    return (c['start'],camera(c,t),sub,move,c['beat']=='hook' and t<1.1)

def draw(m,timeline,t,archive,preview=False,clean=False):
    c=current(timeline,t);mode=c['mode'];angle=camera(c,t)
    # Paper is a neutral stage; proof is the composition, not a framed slide.
    im=Image.new('RGB',(1080,1920),PAPER)
    art=crop(archive,camera_region(m,c,t))
    if mode=='compare':
        place(im,art,(20,325,1010,370))
        place(im,art.transpose(Image.Transpose.ROTATE_180),(20,725,1010,370))
        label(im,'AVANT',298,42,max_lines=1)
        label(im,'APRÈS',704,42,max_lines=1)
    elif mode=='grid':
        regions=list(c.get('regions',['case_left','case_middle','case','case_lower_left','case_lower_middle','case_lower_right']))
        if angle==180:regions=list(reversed(regions))
        for i,r in enumerate(regions):
            tile=crop(archive,m['regions'][r])
            if angle==180:tile=tile.transpose(Image.Transpose.ROTATE_180)
            # Preserve natural row-major reading; 3 columns for six panels.
            cols=3 if len(regions)==6 else 2
            rows=math.ceil(len(regions)/cols);cw=1010//cols;ch=770//rows
            place(im,tile,(25+(i%cols)*cw,315+(i//cols)*ch,cw-8,ch-8))
    elif mode=='row':
        place(im,art,(12,300,1030,800),angle)
    else:
        # Reserve a separate strip for the question instead of covering the original.
        opening=c['beat']=='hook' and t<1.1
        place(im,art,(12,365 if opening else 270,1030,745 if opening or mode=='end' else 840),angle)
        if mode=='end':label(im,c.get('label',''),1045,53,max_lines=1)
    if c['beat']=='hook' and t<1.1:
        label(im,c.get('label','ANECDOTE BD'),320,48,max_lines=1)
    if not clean:
        sub=next((x['text'] for x in reversed(timeline['captions']) if x['start']<=t<x['end']),'')
        if sub:label(im,sub,1140,58,color='white',caption=True,width=760)
    if preview:ImageDraw.Draw(im).text((485,1460),'MAQUETTE MUETTE · NON LIVRABLE',font=font(35),fill=DARK,anchor='mm')
    return im

def audit(timeline,shots):
    """Objective prerequisites, not a taste or retention score."""
    clips=timeline['video'];turns=[c for c in clips if c['mode']=='turn']
    need(len(turns)>=2,'Mouvement démonstratif absent')
    need(all(c['purpose'].strip() for c in clips),'Intention absente')
    need(any(c['mode']=='compare' for c in clips),'Comparaison absente')
    need(len(clips)>len(shots),'Une seule image par phrase')
    flags=[]
    for a,b in zip(clips,clips[1:]):
        if all(a.get(k)==b.get(k) for k in ('asset','region','mode','angle','regions')) and not a.get('keyframes') and not b.get('keyframes'):
            flags.append({'code':'COUPE_SANS_CHANGEMENT_VISUEL','start':b['start']})
    for c in clips:
        if c['end']-c['start']>4 and c['mode']!='compare':
            flags.append({'code':'PLAN_LONG_A_JUGER','start':c['start']})
    return {'clips':len(clips),'turns':len(turns),'flags':flags,
            'human_checks':{'sound':'A_ECOUTER','mute':'A_VISIONNER','audio_only':'A_ECOUTER','phone':'A_VISIONNER','interest':'A_JUGER','emotion':'A_JUGER'},
            'artistic_validated':False,'publication_allowed':False}
