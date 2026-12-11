"""Découpage adaptatif: plans d'illustration indépendants des groupes de voix."""
import re
def direct(beats,archives,fps=30,clips=None):
    clips=clips or {}
    used=set()
    # Réserver d'abord les archives principales: aucune scène ne change de sujet.
    reserved={b['page'] for b in beats}
    for b in beats:
        scene=b['scene'];n=b['frames'];page=b['page']
        same=[k for k,(_,p) in archives.items() if p.get('page')==scene and k!=page and k not in used and k not in reserved]
        # Le temps de lecture prime. Garder au moins une seconde par plan.
        if same and n>=2*fps and scene!=1:
            cut=n//2
            plan=[{'start':0,'end':cut,'page':page},{'start':cut,'end':n,'page':same[0]}]
        elif same and n>=2*fps and scene==1:
            cut=max(24,n//2)
            plan=[{'start':0,'end':cut,'page':page},{'start':cut,'end':n,'page':same[0]}] if n-cut>=fps else [{'start':0,'end':n,'page':page}]
        else:plan=[{'start':0,'end':n,'page':page}]
        for i,p in enumerate(plan):
            words=b['text']
            if scene==1:style='detail'
            elif scene==5:style='whole'
            elif re.search(r'\b(?:19|20)\d{2}\b',words):style='archive'
            elif i or scene==2:style='detail'
            else:style='whole'
            p['variant']={'whole':2,'detail':1,'archive':0}[style]
            p['style']=style
            used.add(p['page'])
        b['visual_plan']=plan
    # Insertion d'un extrait confirmé dans sa scène, en préservant la voix.
    for scene,clip in clips.items():
        options=[b for b in beats if b['scene']==scene and scene not in (1,5) and b['frames']>=2*fps]
        if not options:continue
        b=max(options,key=lambda b:b['frames'])
        p=b['visual_plan'][-1]
        if p['end']-p['start']>=fps:
            p['clip']=scene
    return beats
