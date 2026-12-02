"""A bounded edit experiment inspired by six open-media technical analyses.
No prediction of popularity. Same audio, archive and spoken words in both variants.
Continuous movement is allowed only between explicitly annotated regions.
"""
from copy import deepcopy
from reel_multitrack import make_timeline,draw
from reel_manual import need
import numpy as np
from PIL import Image

def alternative(m,shots):
    result=deepcopy(shots)
    for s in result:
        for i,spec in enumerate(s.get('edit',[])):
            if not i or spec.get('camera_from'):continue
            prev=s['edit'][i-1]
            if (spec['mode'] in ('close','wide','row') and prev['mode'] in ('close','wide','row')
                and spec['asset']==prev['asset'] and spec.get('angle',0)==prev.get('angle',0)
                and spec['region']!=prev['region']):
                spec['camera_from']=prev['region'];spec['camera_seconds']=.65
    return result
def measure(m,timeline,archive):
    duration=timeline['voice']['end'];frames=[]
    # Clean frames at the same sample rate as the open-media benchmark.
    for i in range(max(2,int(duration*4))):
        im=draw(m,timeline,min(i/4,duration-.001),archive,clean=True)
        frames.append(np.asarray(im.resize((90,160),Image.Resampling.BILINEAR).convert('L'),dtype=np.int16))
    diff=np.abs(np.diff(np.asarray(frames),axis=0)).mean(axis=(1,2))
    clips=timeline['video']
    return {'samples':len(frames),'quasi_static_fraction':round(float((diff<1).mean()),4),
            'large_changes':int((diff>=18).sum()),'first_3s_changes':int((diff[:12]>=18).sum()),
            'continuous_paths':sum(bool(c.get('camera_from')) for c in clips),
            'scope':'mesures à 4 Hz sans sous-titres, pas de rétention ou jugement humain'}
def contract(t):
    return [(x['asset'],x['region'],x['mode'],x['angle'],x['start'],x['end'],x.get('regions'),x.get('keyframes')) for x in t['video']]
def revise(m,shots,archive):
    base=make_timeline(m,shots);a=measure(m,base,archive)
    candidate=alternative(m,shots)
    try:
        revised=make_timeline(m,candidate)
        need(contract(base)==contract(revised),'La révision altère les preuves ou ancres')
        b=measure(m,revised,archive)
        # One factor: motivated camera trajectories. Never add decorative motion
        # only to hit a cut rate. If the measured effect is absent, keep original.
        choose=b['continuous_paths']>a['continuous_paths'] and b['quasi_static_fraction']<a['quasi_static_fraction']
        reason='Trajectoires supplémentaires, mêmes preuves, moins de stase mesurée' if choose else 'Pas de bénéfice mesurable sur le critère choisi'
    except ValueError as exc:
        choose=False;b={'rejected':str(exc)};reason='Alternative incompatible'
    return (candidate if choose else shots),{'reference_run':46771270660,'hypothesis':'Le mouvement continu peut réduire la stase sans multiplier les coupes.',
        'original':a,'alternative':b,'selected':'continuous' if choose else 'original','reason':reason,
        'artistic_validated':False,'publication_allowed':False,'human_review_required':True}
