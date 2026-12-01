"""Deux passes de correction mesurées; ni zoom décoratif ni jugement inventé."""
from copy import deepcopy
from reel_visual_geometry import summarize
BLOCK={'MASQUAGE_POTENTIEL','TEXTES_SUPERPOSES','PREUVE_PARTIELLEMENT_HORS_ZONE'}
def states(shot):
    start=shot.get('start',0)
    end=shot.get('end',start+1)
    times=[start]+[c['start'] for c in shot.get('captions',[])]
    if shot.get('action_at') is not None:times.append(shot['action_at']+.1)
    return sorted(set(min(t,end-.001) for t in times))
def inspect(shot,images,hook,draw):
    warnings=[]
    for t in states(shot):
        audit={};draw({**shot,'captions':shot.get('captions',[])},t,images,hook,audit=audit)
        warnings.extend(summarize(audit)['warnings'])
    return warnings
def revise(shots,images,hook,draw):
    final=[];rows=[];unresolved=[];previous=None
    for i,source in enumerate(shots,1):
        options=[]
        for variant in (source.get('layout_variant','standard'),'compact'):
            if any(x[1]==variant for x in options):continue
            candidate=deepcopy(source);candidate['layout_variant']=variant
            try:warnings=inspect(candidate,images,hook,draw)
            except ValueError as exc:warnings=[{'code':'LAYOUT_ERROR','reason':str(exc)}]
            failures=[w for w in warnings if w['code'] in BLOCK|{'LAYOUT_ERROR'}]
            options.append((len(failures),variant,candidate,warnings))
        count,variant,chosen,warnings=min(options,key=lambda x:(x[0],len(x[3]),x[1]!='standard'))
        if count:unresolved.append({'plan':i,'blocking':count})
        v=chosen['visual'];sig=(v['asset'],tuple(v.get('crop') or (0,0,1,1)))
        repeated=sig==previous;previous=sig
        rows.append({'plan':i,'variant':variant,'attempts':[{'variant':x[1],'blocking':x[0],'warnings':x[3]} for x in options],
                     'warnings':warnings,'same_archive_and_crop_as_previous':repeated,
                     'continuity_review':'A_EXAMINER' if repeated else 'NON_REPETE'})
        final.append(chosen)
    return final,{'plans':rows,'unresolved':unresolved,'publication_allowed':False,'human_review':False,
                  'limit':'Mesures de géométrie et répétition de cadrage; pas de note artistique ou de perception humaine inventée.'}
