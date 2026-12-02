"""Constrained visual decisions, not a free-form timeline.
The model selects a composition from physically and linguistically valid options.
Actual proof pixels are attached to the decision. No arbitrary fallback on failure.
"""
from reel_manual import need
from reel_voice_language import tokens
from reel_director_staged import obj,enum,STR,compact,stage
from reel_information_graphics import validate_graphic

def spoken_options(text):
    words=tokens(text)
    # Anchor on a unique word; keep the exact printed phrase for emphasis.
    result=[]
    surface=text.split()
    for i in range(len(surface)):
        for n in (1,2,3):
            part=' '.join(surface[i:i+n]).strip(' ,.!?:;')
            if i+n>len(surface) or not part or len(part)>30:continue
            key=tokens(part)
            if not key or words.count(key[-1])!=1:continue
            if len(key[-1])<4:continue
            pos=words.index(key[-1])
            if pos<1 or pos>=len(words)-1:continue
            if (key[-1],part) not in result:result.append((key[-1],part))
    # Limit context; keep a spread of meaningful candidate positions.
    by={}
    for word,part in result:
        if word not in by or len(tokens(part))>len(tokens(by[word])):by[word]=part
    return list(by.items())[:12]

def candidates(beat,brief,allowed):
    words=tokens(beat['text']);regions=brief['regions'];rows=[]
    def add(region,move,why,**extra):
        shot={'anchor':'start','region':region,'move':move,'why':why,'sound':'none',**extra}
        try:validate_graphic(shot,words,0,len(words),regions,set(allowed))
        except (ValueError,TypeError,KeyError):return
        rows.append(shot)
    # First choose the visual grammar; then select the event from a short
    # list of actual spoken anchors, never OCR or archive transcription.
    for r in allowed:
        add(r,'hold','Lecture stable de la preuve')
        add(r,'push','Entrer progressivement dans la preuve')
        if regions[r].get('rotatable'):add(r,'rotate','Rotation documentaire autorisée')
        for s in allowed:
            if r==s:continue
            a,b,c,d=regions[r]['box'];x,y,z,w=regions[s]['box']
            same=regions[r]['asset']==regions[s]['asset']
            if same and a<=x<z<=c and b<=y<w<=d:
                add(r,'hold','Révéler un détail de la preuve',_kind='focus',_target=s)
            if same:
                add(r,'hold','Construire une comparaison avec deux preuves',_kind='scene',_target=s)
                add(r,'compare','Comparer les deux régions documentées',other_region=s)
        if spoken_options(beat['text']):
            add(r,'hold','Faire apparaître un terme prononcé',_kind='emphasis')
    return rows

def select_scene(beat,brief,allowed,history,style,sheet,folder,judge):
    choices=candidates(beat,brief,allowed)
    spoken=spoken_options(beat['text'])
    # Do not offer graphics if no anchor can actually support them.
    choices=[x for x in choices if not x.get('_kind') or spoken]
    need(choices,'Aucune scène admissible')
    ids={f'V{i+1}':x for i,x in enumerate(choices)}
    overview={k:{'region':v['region'],'motion':v['move'],'graphic':v.get('_kind','none'),'target':v.get('_target',v.get('other_region','none'))} for k,v in ids.items()}
    def valid(v):
        need(v['choice'] in ids and isinstance(v['why'],str) and v['why'].strip(),'Choix visuel invalide')
    from reel_recovery import atomic
    atomic(folder/'visual_options.json',overview)
    decision=stage(folder,'visual_choice',"Choisis une composition pour cette unité. Les images montrent les régions autorisées. Choisis l'option qui rend l'information la plus claire et intéressante, pas le mouvement pour le mouvement. Une scène stable évolutive peut être préférable.\n"+compact({'beat':beat,'options':overview,'previous':history[-1:],'style':style}),obj({'choice':enum(ids),'why':STR}),valid,images=[sheet],judge=judge,limit=220)
    shot=dict(ids[decision['choice']]);shot['why']=decision['why']
    kind=shot.pop('_kind',None);target=shot.pop('_target',None)
    if kind:
        anchors={f'A{i+1}':(word,part) for i,(word,part) in enumerate(spoken)}
        def valid_anchor(v):need(v['anchor'] in anchors,'Ancre non admissible')
        event=stage(folder,'visual_anchor',"Choisis le moment où le graphisme apporte une information nouvelle. Les options sont les mots réellement prononcés (pas le texte de l'archive).\n"+compact({'beat':beat['text'],'kind':kind,'options':anchors}),obj({'anchor':enum(anchors)}),valid_anchor,judge=judge,limit=90)
        word,part=anchors[event['anchor']]
        g={'kind':kind,'anchor':word,'why':shot['why']}
        if kind=='focus':g['target_region']=target
        if kind=='emphasis':g['text']=part
        if kind=='scene':g.update(target_region=target,text=part,text_anchor=word,relation='none',entry='slide')
        shot['graphic']=g
        if beat['role']=='reveal':shot.update(sound='reveal_tick',sound_anchor=word)
        validate_graphic(shot,tokens(beat['text']),0,len(tokens(beat['text'])),brief['regions'],set(allowed))
    return [shot]
