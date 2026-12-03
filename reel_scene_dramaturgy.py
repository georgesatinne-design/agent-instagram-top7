"""Proof-led cinematic writing: the visual action is a prerequisite, not a caption.
No subject-specific script, no word graph, no photograph cycling.
"""
import re,itertools
from reel_cinema_text_model import ask_text
from reel_director_staged import stage,obj,arr,enum,STR,compact,phase
from reel_voice_language import tokens
from reel_cinema_writer import genre,exact,novelty,STOP
from reel_recovery import atomic
def need(ok,msg):
    if not ok:raise ValueError(msg)
def words(s):return tokens(s)
def keywords(s):return {w for w in words(s) if len(w)>=4 and w not in STOP}
def dossier(row,regions):
    return {'fact':row['seed']['fait'],'context':row['seed']['contexte'],'detail':row['seed']['detail'],'records':row['records'],'documented_details':{k:r['claims'] for k,r in regions.items()}}
def physical_contracts(row,regions):
    """Compile affordances from existing verified source coordinates and claims.
    A reversible drawing demands an actual rotation of that drawing, not text.
    """
    s=dossier(row,regions);results={}
    for key,r in regions.items():
        if r['rotatable']:
            claims=r['claims']
            if any(re.search(r'retourn|180|envers|révers',x,re.I) for x in claims):
                results['turn_'+key]={'kind':'rotation','asset':r['asset'],'region':key,'claims':claims,'required':['observe','rotate','compare_orientation']}
    by_asset={}
    for key,r in regions.items():
        if r['rotatable'] or not r['claims']:continue
        group=by_asset.setdefault(r['asset'],{})
        for claim in r['claims']:
            area=(r['crop'][2]-r['crop'][0])*(r['crop'][3]-r['crop'][1])
            if claim not in group or area>group[claim][0]:group[claim]=(area,key)
    for asset,group in by_asset.items():
        if len(group)<3:continue
        # The source brief's region order is the annotated documentary order.
        steps=[{'region':key,'claim':claim} for claim,(_,key) in group.items()][:8]
        results['sequence_'+asset]={'kind':'panel_sequence','asset':asset,'region':steps[0]['region'],'claims':[x['claim'] for x in steps],'steps':steps,'required':['observe','follow_original_panels','reveal_detail']}
    # A portrait cannot serve as visual proof of unrelated dates or stories.
    # An explicitly documented identity, collaboration or chronology can be
    # explained with a diagram plus dated, clearly contextual archival material.
    return results
def dated_events(row):
    """Only explicit dated events from notices, not digit strings in a title.
    Dates must be expressed as a temporal phrase; numeric title substrings
    such as Arizona 1880 and Almanach Spirou 1947 are not events.
    """
    s=' '.join(row['seed'][k] for k in ('fait','contexte','detail'))
    date=r'(?:1[5-9]\d{2}|20\d{2})'
    pattern=r'\b(?:en|depuis|jusqu.en|dès|avant|après|de|à|janvier|février|mars|avril|mai|juin|juillet|août|septembre|octobre|novembre|décembre)\s+('+date+r')\b'
    return sorted(set(re.findall(pattern,s,re.I)),key=int)
def distinct_images(row):
    # Reject same archive series or same depicted subject. Distinct filenames
    # or editorial roles are not evidence of distinct depicted facts.
    a=row['archives'];out=[]
    for x,y in itertools.combinations(a,2):
        d1=keywords(x['description']);d2=keywords(y['description'])
        if not d1 or not d2:continue
        if len(d1&d2)/max(1,min(len(d1),len(d2)))>.38:continue
        if x.get('role')==y.get('role'):continue
        # Both items must have a documentary claim tied to the central fact.
        # A description of a portrait or performance alone is not such a claim.
        if not (x.get('visual_claim') and y.get('visual_claim')):continue
        if x['visual_claim']==y['visual_claim']:continue
        out.append((x['id'],y['id']))
    return out[:8]
def contracts(row,regions):
    c=physical_contracts(row,regions)
    if any(v['kind']=='rotation' for v in c.values()):
        return {k:v for k,v in c.items() if v['kind']=='rotation'}
    if c:return c
    # No generic timeline, nor two contextual photographs sold as a proof.
    # A comparison is allowed only with two explicitly annotated visual claims.
    for a,b in distinct_images(row):
        byid={x['id']:x for x in row['archives']}
        c['compare_'+a+'_'+b]={'kind':'comparison','asset':a,'second_asset':b,'region':'none','claims':[byid[a]['visual_claim'],byid[b]['visual_claim']],'required':['observe','compare','reveal_relation']}
    return c
def qualify(row,regions,out,judge=ask_text):
    c=contracts(row,regions)
    need(c,'RESEARCH : aucune preuve visuelle du fait central; photographies de contexte insuffisantes')
    if all(v['kind']=='rotation' for v in c.values()):
        # The region with a specific, documented two-reading illusion is the
        # smallest useful verified crop, not a model's invented description.
        def area(v):
            l,t,r,b=regions[v['region']]['crop'];return (r-l)*(b-t)
        selected=min(c,key=lambda k:area(c[k]));v=c[selected]
        idea={'decision':'MAKE','contract':selected,'hook_idea':'Faire observer le détail avant sa transformation réelle','surprise':' '.join(v['claims']),'visual_explanation':'Même dessin avant et après rotation, comparaison des lectures','missing_evidence':''}
        atomic(out/'qualified_contract.json',{'decision':idea,'contract':v})
        return v,idea
    if all(v['kind']=='panel_sequence' for v in c.values()):
        selected=max(c,key=lambda k:len(c[k]['steps']));v=c[selected]
        idea={'decision':'MAKE','contract':selected,'hook_idea':'Lire les faits annotés de la planche dans leur ordre','surprise':v['claims'][-1],'visual_explanation':'Cases originales en plein cadre jusqu’au dénouement','missing_evidence':''}
        atomic(out/'qualified_contract.json',{'decision':idea,'contract':v});return v,idea
    # Inspection and comparison require an explicit editorial choice. Reject
    # without needing filler in unused fields, and never demand fake surprise.
    schema=obj({'contract':enum(['RESEARCH']+list(c)),'reason':STR})
    def check(v):
        need(v['contract'] in ['RESEARCH']+list(c) and v['reason'].strip(),'Choix éditorial incomplet')
    prompt='Choisis une action qui démontre un fait intéressant, pas une illustration décorative. Si aucune ne démontre la promesse, choisis RESEARCH. Les seules affirmations visuelles autorisées sont dans ces contrats. '+compact({'facts':dossier(row,regions),'actions':c})
    v=stage(out,'proof_choice',prompt,schema,check,judge=judge,limit=220)
    need(v['contract']!='RESEARCH','RESEARCH : '+v['reason'])
    result=c[v['contract']]
    idea={'decision':'MAKE','contract':v['contract'],'hook_idea':v['reason'],'surprise':' '.join(result['claims']),'visual_explanation':v['reason'],'missing_evidence':''}
    atomic(out/'qualified_contract.json',{'decision':idea,'contract':result})
    return result,idea
def screenplay_schema(contract):
    # Each structural turn is written together with the actual operation.
    return obj({'opening':STR,'observation':STR,'turn':STR,'consequence':STR,'ending':STR,'headline':STR,'anchor':STR})
def check_script(raw,row,contract,regions):
    fields=('opening','observation','turn','consequence','ending')
    texts=[raw[k].strip() for k in fields];beats=[{'text':x} for x in texts]
    n=sum(len(words(x)) for x in texts)
    need(35<=n<=125 and all(3<=len(words(x))<=35 for x in texts),'Scénario trop bref, dense ou long')
    need(3<=len(words(texts[0]))<=17,'Accroche trop longue')
    need(not re.search(r'^(imaginez|saviez-vous|vous n.allez|attendez|plongez|découvrez)',texts[0],re.I),'Accroche creuse')
    need(not re.search(r'\b(légendaire|incontournable|captivantes|visionnaire|inimitable|emblématique|les plus célèbres)\b',' '.join(texts),re.I),'Éloge générique au lieu d’un fait')
    for i,x in enumerate(texts):
        need(all(novelty(x,z)<.70 for z in texts[:i]),'Information redondante')
    need(1<=len(words(raw['headline']))<=6 and len(raw['headline'])<=42 and exact(raw['headline'],texts[0]),'Titre non prononcé')
    need(1<=len(words(raw['anchor']))<=4 and exact(raw['anchor'],texts[2]),'Action non ancrée dans la voix')
    script=' '.join(texts);allowed=compact(dossier(row,regions))
    need(set(re.findall(r'\b(?:1[5-9]\d{2}|20\d{2})\b',script))<=set(re.findall(r'\b(?:1[5-9]\d{2}|20\d{2})\b',allowed)),'Date hors dossier')
    if contract['kind']=='rotation':
        need(re.search(r'retourn|tourn|envers|180|cent quatre.vingt',raw['anchor'],re.I),'Le mot qui commande la rotation est absent')
        for claim in contract['claims']:
            # The central physical observation must be spoken, not a generic
            # statement about the history of the medium.
            common=keywords(claim)&keywords(script)
            need(len(common)>=min(3,len(keywords(claim))),'Détail concret de la preuve absent du récit')
    if contract['kind']=='chronology':
        need(all(d in script for d in contract['dates']),'Les repères chronologiques doivent être prononcés')
    return {'genre':genre(row),'narration':script,'beats':beats,'promise':texts[0],'payoff':texts[-1],'headline':raw['headline'],'anchor':raw['anchor'],'sources':[p['id'] for p in row['records']]}
def action_word(text,kind):
    w=words(text)
    patterns={'rotation':r'^(?:retourn|tourn|pivot|invers)','inspection':r'^(?:regard|observ|suiv|remarqu|voici|inspect)','comparison':r'^(?:compar|oppos|contrairement|tandis|mais|différ)'}
    pattern=patterns[kind]
    candidates=[x for x in w if re.search(pattern,x,re.I) and w.count(x)==1]
    need(candidates,'Action concrète non prononcée')
    return candidates[0]
def headline_from_voice(opening):
    # A headline is optional; the real spoken hook and the archive already
    # constitute the opening. No separate creative decision for a duplicate.
    return ''
def compile_screenplay(raw,row,contract,regions):
    """The author writes ONLY spoken French. Timing and titles are compiled.
    A short imperative (e.g. « Retournez-la. ») is a valid dramatic beat.
    """
    from reel_cinema_writer import split_narration
    before=raw['before'].strip();action=raw['action'].strip();after=raw['after'].strip()
    for x in (before,action,after):need(x and not re.search(r'\b(?:A[1-9]|P[1-9]|RESEARCH|MAKE|rotation\.)\b',x),'Note technique dans la voix')
    n=len(words(before+' '+action+' '+after))
    need(20<=n<=135,'Récit oral incomplet ou trop dense (20–135 mots)')
    pre=split_narration(before);post=split_narration(after)
    need(pre and post and 4<=len(words(pre[0]['text']))<=28,'Accroche orale absente ou trop longue')
    need(1<=len(words(action))<=30 and 8<=len(words(after)),'Conséquence de l’action insuffisante')
    anchor=action_word(action,contract['kind'])
    beats=pre+[{'text':action}]+post;action_index=len(pre)
    need(3<=len(beats)<=10 and all(1<=len(words(b['text']))<=42 for b in beats),'Découpage oral non exploitable')
    script=' '.join(b['text'] for b in beats)
    need(not re.search(r'\b(légendaire|incontournable|captivantes|visionnaire|inimitable|emblématique|les plus célèbres)\b',script,re.I),'Éloge générique au lieu d’un fait')
    need(not re.search(r'^(?:imaginez|saviez-vous|vous n.allez|attendez|plongez|découvrez)',before,re.I),'Accroche creuse')
    for i,b in enumerate(beats):
        need(all(novelty(b['text'],p['text'])<.82 for p in beats[:i]),'Information redondante')
    source=compact(dossier(row,regions))
    need(set(re.findall(r'\b(?:1[5-9]\d{2}|20\d{2})\b',script))<=set(re.findall(r'\b(?:1[5-9]\d{2}|20\d{2})\b',source)),'Date hors dossier')
    if contract['kind']=='rotation':
        # The two concrete readings must be narrated, not merely the technique.
        for claim in contract['claims']:
            common=keywords(claim)&keywords(script)
            need(len(common)>=min(3,len(keywords(claim))),'Détail concret de la preuve absent du récit')
        # A real physical effect should not be narrated as a vague story about a technique.
        need(len(keywords(before)&keywords(' '.join(contract['claims'])))>=1,'Observation de la première lecture absente')
        need(len(keywords(after)&keywords(' '.join(contract['claims'])))>=1,'Observation de la deuxième lecture absente')
    return {'genre':genre(row),'narration':script,'beats':beats,'promise':beats[0]['text'],'payoff':beats[-1]['text'],'headline':headline_from_voice(before),'anchor':anchor,'action_index':action_index,'sources':[p['id'] for p in row['records']]}
def write(row,regions,contract,idea,out,judge=ask_text,feedback=''):
    if contract['kind']=='panel_sequence':return write_panels(row,contract,out,judge,feedback)
    prompt='Tu écris ce que la voix française dira, pas un plan, pas des titres. Dossier factuel : '+compact(dossier(row,regions))+'\nAction visuelle réellement possible : '+compact(contract)+"""
Raconte une découverte concrète avec des phrases naturelles, 40 à 90 mots au total. Trois champs contenant uniquement les mots prononcés:
before : une accroche concrète et ce que le spectateur doit observer sur l'image AVANT l'action.
action : une phrase orale, même très courte, qui contient le verbe explicite de l'action (tourner/retourner pour rotation; regarder/observer pour inspection; comparer pour comparaison).
after : ce que le spectateur voit APRES l'action, puis la conséquence culturelle exacte, sans répétition.
Pour une rotation, décris ce que le dessin représente avant et ce qu'il représente après, en te limitant aux détails explicitement documentés. Aucune invention à partir d'une photographie. Ne dis pas de titre, d'identifiants d'archives, de notes de réalisation, de promesse artificielle ni de CTA. Ne paraphrase pas trois fois le même fait. Écris à l'oral, pas une suite de groupes nominaux ou de dates."""
    if feedback:prompt+='\nRéécriture de fond demandée : '+feedback
    schema=obj({'before':STR,'action':STR,'after':STR})
    v=stage(out,'spoken_scene_rewrite' if feedback else 'spoken_scene',prompt,schema,lambda x:compile_screenplay(x,row,contract,regions),judge=judge,limit=480)
    story=compile_screenplay(v,row,contract,regions)
    # A distinct writing task adds cultural identity/context, rather than asking
    # the model to repeat its rejected miniature script at greater length.
    if contract['kind']=='rotation':
        context_prompt='Écris UNE phrase orale de 8 à 22 mots identifiant l’œuvre ou l’auteur et expliquant la règle de lecture ou l’intérêt culturel. Ne répète pas la découverte déjà prononcée. N’invente rien. '+compact({'facts':{k:row['seed'][k] for k in ('fait','contexte','detail')},'details':[c for z in regions.values() for c in z['claims']][:10],'already_spoken':story['narration']})
        def validate_context(x):
            t=x['text'].strip();need(7<=len(words(t))<=32 and novelty(t,story['narration'])<.65,'Contexte absent ou redondant')
            source=compact(dossier(row,regions));need(set(re.findall(r'\b(?:1[5-9]\d{2}|20\d{2})\b',t))<=set(re.findall(r'\b(?:1[5-9]\d{2}|20\d{2})\b',source)),'Date hors dossier')
        try:
            extra=stage(out,'culture_rewrite' if feedback else 'culture',context_prompt,obj({'text':STR}),validate_context,judge=judge,limit=180)
            story=compile_screenplay({**v,'after':v['after']+' '+extra['text']},row,contract,regions)
        except (ValueError,RuntimeError,OSError) as exc:
            # Preserve the valid main discovery for a working cut; never
            # let missing cultural context count as a validated film.
            story['writing_issues']=['Contexte culturel à compléter : '+str(exc)[:400]]
    return story
def compile_panels(raw,row,contract):
    texts=[raw['s'+str(i)].strip() for i in range(len(contract['steps']))]
    need(25<=sum(len(words(x)) for x in texts)<=145,'Narration de planche incomplète')
    for i,(text,step) in enumerate(zip(texts,contract['steps'])):
        need(4<=len(words(text))<=32,'Une unité orale brève par case')
        need(len(keywords(text)&keywords(step['claim']))>=1,'La voix ne raconte pas le fait de la case '+str(i))
        need(all(novelty(text,x)<.8 for x in texts[:i]),'Répétition entre cases')
    script=' '.join(texts);source=compact({'seed':row['seed'],'claims':contract['claims']})
    need(set(re.findall(r'\b(?:1[5-9]\d{2}|20\d{2})\b',script))<=set(re.findall(r'\b(?:1[5-9]\d{2}|20\d{2})\b',source)),'Date hors dossier')
    return {'genre':genre(row),'narration':script,'beats':[{'text':x} for x in texts],'promise':texts[0],'payoff':texts[-1],'headline':'','anchor':'','action_index':1,'sources':[p['id'] for p in row['records']]}
def write_panels(row,contract,out,judge=ask_text,feedback=''):
    steps=contract['steps'];schema=obj({'s'+str(i):STR for i in range(len(steps))})
    prompt='Raconte cette histoire en français oral vivant. Chaque champ est prononcé pendant la case originale correspondante. '+compact({'contexte':row['seed']['contexte'],'cases':{'s'+str(i):x['claim'] for i,x in enumerate(steps)}})+'\nCommence par le fait intrigant, identifie les personnages, installe objectif et obstacle, garde le dernier fait comme surprise. 8 à 22 mots par case, sans inventer des paroles, personnages, chiffres ou événements, sans éloge ni note technique.'
    if feedback:prompt+='\nRéécriture de fond : '+feedback
    v=stage(out,'panel_story_rewrite' if feedback else 'panel_story',prompt,schema,lambda x:compile_panels(x,row,contract),judge=judge,limit=620)
    return compile_panels(v,row,contract)
def editorial_check(row,regions,contract,story,out,judge=ask_text):
    schema=obj({'issues':arr(STR,0,4),'reason':STR})
    v=stage(out,'screenplay_review','Vérifie le film parlé contre les seuls faits autorisés. Refuse invention, éloge gratuit, répétition, absence de surprise, détail visuel non décrit, ou action qui ne démontre pas la promesse. Ne demande pas de rajouter des faits absents du dossier. '+compact({'facts':{k:row['seed'][k] for k in ('fait','contexte','detail')},'claims':contract['claims'],'narration':story['narration']}),schema,lambda x:need(bool(x['reason'].strip()),'Critique vide'),judge=judge,limit=300)
    return v
