"""Original short-form writing and documentary visual decisions.
No source-text compilation, photo cycling, per-subject script or fabricated fact.
"""
import json,re
from pathlib import Path
from reel_recovery import atomic
from reel_voice_language import tokens
from reel_director_staged import stage,obj,arr,enum,STR,compact
from reel_creative_v2 import ask
from reel_cinema_text_model import ask_text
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
def documented_dossier(row):
    # The archived failure invented a story about a photo of two men. Never
    # give contextual photo metadata to the script writer as narrative facts.
    return {'fact':row['seed']['fait'],'context':row['seed']['contexte'],'detail':row['seed']['detail'],'records':row['records']}
def genre(row):
    key=(row.get('topic') or row['id']).split('-')[0]
    if key in {'astro','blackjack','saphir','tezuka','phoenix','hokusai','naruto','manga','dragon','one'}:return 'MANGA'
    if key in {'superman','spiderman','wonderwoman','peanuts','franklin','mad','batman','urban','krazykat','yellowkid','mccay','verbeek','little'}:return 'COMICS'
    return 'BD'
def complete_story(raw,row):
    narration=raw['narration'].strip();beats=split_narration(narration)
    need(bool(beats),'Texte oral vide')
    # Only the actual spoken narration contains the story; no hidden payoff field.
    story={'genre':genre(row),'promise':beats[0]['text'],'payoff':beats[-1]['text'],'narration':narration,'sources':[p['id'] for p in row['records']]}
    story=normalize_story(story,row)
    source=compact(documented_dossier(row))
    allowed=set(re.findall(r'\b(?:1[5-9]\d{2}|20\d{2})\b',source))
    need(set(re.findall(r'\b(?:1[5-9]\d{2}|20\d{2})\b',narration))<=allowed,'Date non documentée dans la voix')
    fact={w for w in words(row['seed']['fait']) if len(w)>=4 and w not in STOP}
    voiced=set(words(narration))
    need(len(fact&voiced)>=min(2,len(fact)),'Le fait central n’est pas réellement prononcé')
    return story
def draft(row,out,judge=ask,feedback=''):
    model=ask_text if judge is ask else judge
    dossier=compact(documented_dossier(row))
    prompt='Écris uniquement le texte que la voix dira, en français oral vivant. Entre 55 et 110 mots. Le sujet et la découverte doivent être dits explicitement, pas seulement suggérés. Dossier : '+dossier+"""
Le premier mouvement doit intriguer immédiatement; la première réponse survient tôt, puis un second élément concret enrichit la découverte. La fin tient la promesse, sans CTA ni commentaire vague. Ne donne pas de plan ou de description de photo. Ne crée ni chiffre, ni date, ni nom, ni causalité, ni interprétation hors dossier. Utilise des phrases naturelles de longueurs variées. Le champ narration contient TOUT le texte du film, y compris la révélation et le nom de l'œuvre. Un seul champ JSON: narration."""
    if feedback:prompt+='\nRéécriture de fond, corriger : '+feedback
    raw=stage(out,'narration_rewrite' if feedback else 'narration',prompt,obj({'narration':STR}),lambda v:complete_story(v,row),judge=model,limit=440)
    return complete_story(raw,row)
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
def selected_beats(story):
    """First scene, early reward, later revelation; variable count by story length."""
    n=len(story['beats'])
    return sorted({0,max(1,(n-1)//3),max(2,2*(n-1)//3),n-1})
def options_by_slot(story):
    from reel_cinema_canvas import title_fits
    spans=phrases(story);result=[]
    for b in selected_beats(story):
        opts={k:p for k,p in spans.items() if p['beat']==b and title_fits(p['label']) and len(p['label'])<=26}
        if not opts:
            opts={k:p for k,p in spans.items() if p['beat']==b and title_fits(p['label'])}
        need(opts,'Aucun extrait lisible pour une unité')
        result.append(opts)
    return result
def visual_options(story,images,regions):
    """The model selects legal choices, not arbitrary event times or image IDs.
    Every slot uses a separate enum containing only its own spoken phrases.
    """
    slots=options_by_slot(story)
    available=list(images);need(available,'Archive absente')
    props={'language':enum([k for k in LANGUAGES if k!='demonstration' or regions]),'opening_asset':enum(available)}
    for i,spans in enumerate(slots):
        props['phrase_'+str(i)]=enum(list(spans))
        if i:
            # At least one real graphic concept, never an alternating gallery.
            props['action_'+str(i)]=enum(['connect','contrast','advance','reveal'])
    if regions:
        props['manipulation']=enum(['none']+list(regions))
    else:props['manipulation']=enum(['none'])
    return slots,obj(props)
def compile_decision(raw,story,images,regions,slots):
    events=[]
    language=raw['language']
    # The opening is a source-authenticated object. Later visual concepts remain
    # on stage as explicit relationships; no unrelated second photo may replace it.
    aid=raw['opening_asset'];need(aid in images,'Archive absente')
    region=raw['manipulation'];r=regions.get(region)
    if r is not None:need(r['asset']==aid,'La manipulation ne porte pas sur l’archive choisie')
    if language=='demonstration':need(r is not None,'Démonstration sans région réelle')
    for i,options in enumerate(slots):
        key=raw['phrase_'+str(i)];need(key in options,'Extrait hors moment narratif')
        p=options[key];action='establish' if i==0 else raw['action_'+str(i)]
        target=-1 if i==0 else (i-1)
        asset=aid if i==0 else 'none';reg='none'
        # A verified transformation is activated only where its words are
        # pronounced. If no such unit exists, the plan must be rethought.
        if r and i>0 and i==len(slots)-2:
            text=story['beats'][p['beat']]['text']
            if r.get('rotatable') and re.search(r'retourn|tourn|envers|180|cent quatre.vingt',text,re.I):
                action='rotate';asset=aid;reg=region;target=0
            elif not r.get('rotatable'):
                # Lexical support for focusing a real annotated detail.
                q=set(words(text));hits=max((len(q&set(words(c))) for c in r.get('claims',[])),default=0)
                if hits>=3:action='focus';asset=aid;reg=region;target=0
        events.append({'phrase':key,**p,'asset':asset,'region':reg,'action':action,'target':target,'reason':'Archive authentifiée et contexte' if i==0 else 'Développement de la notion prononcée'})
    if language=='demonstration':
        need(any(e['action'] in ('focus','rotate') for e in events),'Manipulation sans ancre dans la narration')
    v={'language':language,'concept':'Construction progressive des relations et transformations choisies pour le récit','title':events[0]['label'],'events':events,'origin':'slot-bound semantic direction'}
    validate_visual(v,story,images,regions)
    return v
def direct(row,story,images,regions,out,judge=ask,feedback=''):
    model=ask_text if judge is ask else judge
    slots,schema=visual_options(story,images,regions)
    descriptions=[{'id':a['id'],'role':a.get('role',''),'description':a.get('description','')[:240],'relevance':a.get('relevance','')[:120]} for a in row['archives']]
    prompt='Choisis une mise en scène documentaire qui explique le fait et sa découverte. Récit : '+story['narration']+'\nFaits : '+compact(documented_dossier(row))+'\nArchives : '+compact(descriptions)+'\nDétails réellement annotés : '+compact(regions)+'\nMoments de parole et extraits possibles : '+compact([{k:p['label'] for k,p in opts.items()} for opts in slots])+"""
Choisis une grammaire: relationship pour relier des personnes ou des influences, transformation pour avant/après, timeline pour une succession datée, investigation pour une découverte par indices, demonstration seulement pour manipuler une région annotée. Pour chaque moment i, choisis phrase_i qui apporte l'information la plus concrète et intelligible (pas une formule vide), puis action_i: connect pour une relation, contrast pour une opposition, advance uniquement pour une succession temporelle, reveal pour une découverte. L'ouverture sélectionne UNE archive pertinente; les autres moments sont des concepts graphiques qui évoluent autour de cette archive. Ne déduis aucun fait du simple portrait. manipulation=none sauf si le récit explique explicitement un détail documenté de cette archive. Réponds seulement avec les identifiants autorisés."""
    if feedback:prompt+='\nRéparer : '+feedback
    raw=stage(out,'semantic_slots_repair' if feedback else 'semantic_slots',prompt,schema,lambda v:compile_decision(v,story,images,regions,slots),judge=model,limit=320)
    return compile_decision(raw,story,images,regions,slots)
def critique(row,story,v,out,judge=ask):
    schema=obj({'problems':arr(STR,0,4),'reason':STR})
    def check(x):need(x['reason'].strip() and all(z.strip() for z in x['problems']),'Critique vide')
    prompt='Critique indépendante et sévère. Identifie les faits non étayés, le manque de surprise, la récitation, le rythme plat, une association visuelle gratuite ou une causalité inventée. Donne des corrections réalisables; ne donne pas une approbation artistique. Dossier '+compact(context(row))+'\nRécit '+compact(story)+'\nConstruction '+compact(v)
    return stage(out,'editorial_critique',prompt,schema,check,judge=ask_text if judge is ask else judge,limit=250)
