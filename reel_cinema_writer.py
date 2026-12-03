"""Original short-form writing and documentary visual decisions.
No source-text compilation, photo cycling, per-subject script or fabricated fact.
"""
import json,re
from pathlib import Path
from reel_recovery import atomic
from reel_voice_language import tokens
from reel_director_staged import stage,obj,arr,enum,STR,compact
from reel_creative_v2 import ask
from reel_editorial_batch_v11 import context,audience_context
LANGUAGES=('relationship','transformation','timeline','investigation','demonstration')
ACTIONS=('establish','connect','contrast','advance','reveal','focus','rotate')
STOP=set('le la les un une des du de d et a à en au aux est sont il elle ils elles ce cette ces se qui que qu dans sur pour par son sa ses plus comme aussi ne pas l y avec puis même donc'.split())
def need(ok,msg):
    if not ok:raise ValueError(msg)
def words(s):return tokens(s)
def exact(text,speech):
    t=words(text);s=words(speech)
    return bool(t) and any(s[i:i+len(t)]==t for i in range(len(s)-len(t)+1))
def novelty(a,b):
    a=set(words(a));b=set(words(b));return len(a&b)/max(1,len(a|b))
def split_narration(text):
    text=' '.join(text.split())
    parts=[s.strip() for s in re.split(r'(?<=[.!?…])\s+',text) if s.strip()]
    out=[]
    for p in parts:
        if len(words(p))>30:
            sub=[q.strip() for q in re.split(r'(?<=[,;:])\s+',p) if q.strip()]
            if len(sub)>1:out.extend(sub);continue
        out.append(p)
    merged=[]
    for p in out:
        if merged and len(words(p))<4:merged[-1]+=' '+p
        else:merged.append(p)
    return [{'text':p} for p in merged]
def story_schema(ids):
    return obj({'genre':enum(('BD','MANGA','COMICS')),'promise':STR,'payoff':STR,'narration':STR,'sources':arr(enum(ids),1,len(ids))})
def normalize_story(raw,row):
    s={**raw,'beats':split_narration(raw['narration'])}
    beats=s['beats'];ids={p['id'] for p in row['records']}
    n=sum(len(words(b['text'])) for b in beats)
    need(45<=n<=145 and 3<=len(beats)<=10,'Récit original de 45–145 mots et 3–10 unités')
    need(4<=len(words(beats[0]['text']))<=28,'Accroche orale concise')
    need(s['genre'] in ('BD','MANGA','COMICS') and s['promise'].strip() and s['payoff'].strip(),'Promesse et révélation')
    need(bool(s['sources']) and set(s['sources'])<=ids,'Sources non citées')
    for i,b in enumerate(beats):
        need(4<=len(words(b['text']))<=42,'Unité orale trop dense')
        need(all(novelty(b['text'],p['text'])<.82 for p in beats[:i]),'Information narrative répétée')
    seed=' '.join(str(row['seed'].get(k,'')) for k in ('hook','fait','contexte','detail'))
    verbatim=sum(1 for b in beats if exact(b['text'],seed))
    need(verbatim<max(2,len(beats)-1),'Texte de banque recopié au lieu d’un scénario')
    need(not re.search(r'99\s*%|attendez la fin|vous n.allez jamais croire|abonne.toi',beats[0]['text'],re.I),'Faux suspense')
    return s
def draft(row,out,judge=ask,feedback=''):
    ids=[p['id'] for p in row['records']]
    prompt='Tu écris un vrai microdocumentaire oral en français, pour quelqu’un qui ignore l’anecdote. '+audience_context(row)+'\nDossier documentaire : '+compact(context(row))+"""
Écris UN récit original de 55 à 110 mots, en phrases orales courtes, pas une liste, pas des titres. Commence par un paradoxe concret ou une action surprenante, identifie le sujet, délivre une première réponse très vite puis une conséquence ou une découverte différente. Varie longueur et rythme. La dernière phrase apporte la réponse et donne envie de raconter ce fait. Ne récite pas la banque, ne crée pas de fausse intrigue. Ne complète aucun détail, nom, chiffre, dialogue ou causalité hors dossier. Donne genre, promesse, révélation, narration continue et identifiants P des notices réellement utilisées. N'écris pas la mise en scène dans la narration. """
    if feedback:prompt+='\nÀ corriger : '+feedback
    raw=stage(out,'story_rewrite' if feedback else 'story',prompt,story_schema(ids),lambda v:normalize_story(v,row),judge=judge,limit=800)
    return normalize_story(raw,row)
def phrases(story):
    """Enumerate exact speech spans. Model selects IDs, never invents text or timing."""
    result={}
    for i,b in enumerate(story['beats']):
        raw=b['text'].split();candidates=[]
        for j in range(len(raw)):
            for k in range(j+1,min(len(raw),j+4)+1):
                label=' '.join(raw[j:k]).strip(' ,.!?…:;«»"')
                w=words(label)
                if not w or len(w)>7 or len(label)>39:continue
                if w[0] in STOP or w[-1] in STOP:continue
                meaningful=[x for x in w if x not in STOP and len(x)>=3]
                if not meaningful:continue
                start=sum(len(words(t)) for t in raw[:j])
                end=start+len(w)
                score=len(meaningful)*2+int(any(c.isdigit() for c in label))*2+int(label[0].isupper())-.3*len(w)
                candidates.append((score,j,k,label,start,end))
        seen=set();picked=[]
        for item in sorted(candidates,key=lambda x:(-x[0],x[1],x[2])):
            _,j,k,label,start,end=item
            key=tuple(words(label))
            if key in seen:continue
            if len(picked)>=7:break
            seen.add(key);picked.append(item)
        # Guarantee a short subject fragment, including common determiners if needed.
        if not picked:
            label=' '.join(raw[:3]).strip(' ,.!?…:;')
            picked=[(0,0,3,label,0,len(words(label)))]
        for n,(_,j,k,label,start,end) in enumerate(sorted(picked,key=lambda x:(x[1],x[2]))):
            result[f'B{i}_{n}']={'beat':i,'label':label,'lo':start,'hi':end}
    return result
def visual_schema(assets,options,regions):
    return obj({'language':enum(LANGUAGES),'concept':STR,'title':enum(options),
       'events':arr(obj({'phrase':enum(options),'asset':enum(['none']+assets),'region':enum(['none']+regions),
         'action':enum(ACTIONS),'target':{'type':'integer','minimum':-1,'maximum':4},'reason':STR}),3,5)})
def normalize_visual(raw,story,images,regions,spans):
    v={**raw,'title':spans[raw['title']]['label'],'events':[]}
    need(spans[raw['title']]['beat']==0,'Titre hors ouverture')
    for i,e in enumerate(raw['events']):
        p=spans[e['phrase']];v['events'].append({**e,**p})
    validate_visual(v,story,images,regions)
    return v
def validate_visual(v,story,images,regions):
    from reel_cinema_canvas import title_fits
    events=v['events'];need(v['language'] in LANGUAGES and v['concept'].strip(),'Intention visuelle absente')
    need(title_fits(v['title']) and exact(v['title'],story['beats'][0]['text']),'Titre illisible ou non prononcé')
    need(3<=len(events)<=5 and events[0]['beat']==0 and events[0]['action']=='establish','Objet initial absent')
    need(len(set(x['beat'] for x in events))>=3 and all((a['beat'],a['hi'])<=(b['beat'],b['hi']) for a,b in zip(events,events[1:])),'Progression visuelle insuffisante')
    need(len({x['phrase'] for x in events})==len(events),'Objet répété')
    need(any(x['asset']!='none' for x in events),'Archive réelle absente')
    need(any(x['asset']=='none' for x in events),'PowerPoint : uniquement des photos')
    need(any(x['action'] in ('connect','contrast','focus','rotate','advance') for x in events[1:]),'Aucune relation ni transformation')
    seen=set()
    for i,e in enumerate(events):
        need(e['asset'] in ['none']+list(images) and e['reason'].strip() and e['action'] in ACTIONS,'Objet incomplet')
        need(0<=e['beat']<len(story['beats']) and exact(e['label'],story['beats'][e['beat']]['text']),'Concept non prononcé')
        need((i==0 and e['target']==-1) or (i>0 and 0<=e['target']<i),'Relation sans objet antérieur')
        if e['region']!='none':need(e['region'] in regions and regions[e['region']]['asset']==e['asset'],'Région non documentée')
        if e['action']=='rotate':
            need(e['region'] in regions and regions[e['region']]['rotatable'] and events[e['target']]['asset']==e['asset'],'Rotation non démontrable')
        if e['action']=='focus':
            need(e['region'] in regions and events[e['target']]['asset']==e['asset'],'Détail sans archive persistante')
        if e['action'] not in ('focus','rotate') and e['asset']!='none':
            need(e['asset'] not in seen,'Réutilisation d’une photo comme nouvelle carte');seen.add(e['asset'])
        if e['action']=='establish':need(i==0,'Redémarrage de scène')
    if v['language']=='demonstration':need(any(e['action'] in ('focus','rotate') for e in events),'Démonstration sans manipulation documentée')
def direct(row,story,images,regions,out,judge=ask,feedback=''):
    from PIL import Image,ImageOps,ImageDraw
    options=phrases(story);assets=[{k:x.get(k,'') for k in ('id','description','role','relevance','author')} for x in row['archives']]
    pictures=[]
    for aid,im in list(images.items())[:5]:
        p=ImageOps.contain(im,(500,500));sheet=Image.new('RGB',(p.width,p.height+24),'white');sheet.paste(p,(0,24));ImageDraw.Draw(sheet).text((4,4),aid,fill='black');pictures.append(sheet)
    prompt='Récit : '+compact(story)+'\nExtraits prononcés (ID -> moment et texte) : '+compact({k:[v['beat'],v['label']] for k,v in options.items()})+'\nArchives authentiques : '+compact(assets)+'\nRégions documentées : '+compact(regions)+"""
Dirige une vidéo, jamais un diaporama. Choisis une grammaire adaptée au récit : relationship pour des entités reliées, transformation pour avant/après, timeline pour une progression, investigation pour des indices, demonstration pour manipuler une région documentée. Écris un concept visuel et 3 à 5 événements qui MODIFIENT la compréhension dans un espace continu. Les événements sélectionnent les identifiants d'extraits EXACTS fournis; le titre sélectionne un ID B0. Au moins trois unités différentes, ordre chronologique de parole. Premier événement establish, target=-1, idéalement une archive pertinente. Les suivants connect (relation), contrast (comparaison), advance (progression temporelle), reveal (nouvel indice), focus ou rotate (uniquement une région documentée sur la même archive que target). target est l'index d'un événement antérieur, 0-based. Au moins une archive réelle et une notion graphique sans photo. Une photo ne peut pas être réintroduite comme nouvel objet. Une archive de contexte ne prouve pas le fait. N'utilise pas d'image juste pour illustrer un mot. Le sens vient de la relation, de la transformation ou de la démonstration, pas du nombre de photos."""
    if feedback:prompt+='\nRéparation : '+feedback
    raw=stage(out,'visual_rewrite' if feedback else 'visual',prompt,visual_schema(list(images),list(options),list(regions)),lambda v:normalize_visual(v,story,images,regions,options),images=pictures,judge=judge,limit=850)
    return normalize_visual(raw,story,images,regions,options)
def critique(row,story,v,out,judge=ask):
    schema=obj({'problems':arr(STR,0,4),'reason':STR})
    def check(x):need(x['reason'].strip() and all(z.strip() for z in x['problems']),'Critique vide')
    prompt='Critique indépendante et sévère. Identifie les faits non étayés, le manque de surprise, la récitation, le rythme plat, une association visuelle gratuite ou une causalité inventée. Donne des corrections réalisables; ne donne pas une approbation artistique. Dossier '+compact(context(row))+'\nRécit '+compact(story)+'\nConstruction '+compact(v)
    return stage(out,'editorial_critique',prompt,schema,check,judge=judge,limit=400)
