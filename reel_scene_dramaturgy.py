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
    for x,y in itertools.permutations(regions,2):
        a,b=regions[x],regions[y]
        if a['asset']==b['asset'] and a['crop']!=b['crop'] and not a['rotatable'] and not b['rotatable'] and a['claims']!=b['claims']:
            results['read_'+x+'_'+y]={'kind':'inspection','asset':a['asset'],'region':x,'second_region':y,'claims':a['claims']+b['claims'],'required':['observe','inspect','reveal_detail']}
    # A portrait cannot serve as visual proof of unrelated dates or stories.
    # An explicitly documented identity, collaboration or chronology can be
    # explained with a diagram plus dated, clearly contextual archival material.
    return results
def distinct_images(row):
    # Distinct archival subjects, not alternate shots of the same photo session.
    a=row['archives'];out=[]
    for x,y in itertools.combinations(a,2):
        d1=keywords(x['description']+' '+x['relevance']);d2=keywords(y['description']+' '+y['relevance'])
        if len(d1&d2)/max(1,len(d1|d2))>.43:continue
        if x.get('role')==y.get('role'):continue
        out.append((x['id'],y['id']))
    return out[:8]
def contracts(row,regions):
    c=physical_contracts(row,regions)
    if any(v['kind']=='rotation' for v in c.values()):
        # Do not let a generic diagram replace the central physical discovery.
        return {k:v for k,v in c.items() if v['kind']=='rotation'}
    if c:return c
    s=' '.join(row['seed'][k] for k in ('fait','contexte','detail'))
    # A real pair of subjects is required for comparison or influence.
    for a,b in distinct_images(row):
        c['compare_'+a+'_'+b]={'kind':'comparison','asset':a,'second_asset':b,'region':'none','claims':[row['seed']['fait']],'required':['observe','compare','reveal_relation']}
    dates=sorted(set(re.findall(r'\b(?:1[5-9]\d{2}|20\d{2})\b',s)),key=int)
    if len(dates)>=2 and int(dates[-1])>int(dates[0]):
        for a in row['archives'][:2]:
            c['time_'+a['id']]={'kind':'chronology','asset':a['id'],'region':'none','dates':dates,'claims':[row['seed']['fait'],row['seed']['contexte'],row['seed']['detail']],'required':['observe','time_build','time_result']}
    return c
def qualify(row,regions,out,judge=ask_text):
    c=contracts(row,regions);need(c,'Pas de démonstration disponible : chercher une archive ou une autre histoire')
    choices=list(c)
    schema=obj({'decision':enum(['MAKE','RESEARCH']),'contract':enum(choices),'hook_idea':STR,'surprise':STR,'visual_explanation':STR,'missing_evidence':STR})
    def check(v):
        need(v['contract'] in c and v['decision'] in ('MAKE','RESEARCH'),'Sélection invalide')
        need(all(v[k].strip() for k in ('hook_idea','surprise','visual_explanation')),'Intention vide')
    prompt='Tu es rédacteur en chef. Ne retiens pas une simple date, un pseudonyme, une biographie élogieuse ou une durée banale. Cherche un fait précis que quelqu’un aurait envie de transmettre et que l’image peut expliquer. Dossier '+compact(dossier(row,regions))+'\nArchives '+compact([{k:a.get(k,'') for k in ('id','description','role','relevance')} for a in row['archives']])+'\nActions réellement réalisables '+compact(c)+"""
Choisis le contrat dont l'action démontre le fait central et une idée d'ouverture très concrète. Si les preuves ou l'intérêt manquent, décision RESEARCH, pas MAKE par défaut. Les photos de personnes ne prouvent pas leur rôle historique. N'invente pas de surprise."""
    v=stage(out,'editorial_selection',prompt,schema,check,judge=judge,limit=350)
    atomic(out/'qualified_contract.json',{'decision':v,'contract':c[v['contract']]})
    need(v['decision']=='MAKE','Sujet à rechercher : '+v['missing_evidence'])
    return c[v['contract']],v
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
def write(row,regions,contract,idea,out,judge=ask_text,feedback=''):
    prompt='Écris un film court oral, PAS un texte de présentation. Le spectateur regarde une action précise. Faits '+compact(dossier(row,regions))+'\nContrat visuel '+compact(contract)+'\nIntention '+compact(idea)+"""
Cinq mouvements parlés originaux et brefs: opening = intrigue concrète immédiate (pas « imaginez », « saviez-vous », ni éloge); observation = ce que le spectateur doit observer avant le changement; turn = la phrase qui accompagne l'action réelle (rotation, inspection, comparaison ou déroulement du temps); consequence = ce que l'action vient de faire comprendre, avec un détail exact de la preuve; ending = conséquence culturelle ou réponse concise, pas une répétition ni un CTA. 40 à 95 mots, pas de remplissage. Pour une rotation, décris concrètement ce que le détail représente AVANT et APRÈS, puis dis le mot qui commande la rotation au milieu. Pour une chronologie, les dates sont prononcées et la progression est le sujet, pas une liste de dates. Pour une comparaison, ne prétends pas que les deux images se ressemblent si ce n'est pas documenté. N'invente ni histoire, ni émotion d'une personne, ni date, ni cause. headline = quelques mots réellement prononcés dans opening. anchor = le mot ou court groupe exact qui déclenche l'action dans turn."""
    if feedback:prompt+='\nRéécriture de fond à partir des défauts constatés : '+feedback
    v=stage(out,'screenplay_rewrite' if feedback else 'screenplay',prompt,screenplay_schema(contract),lambda x:check_script(x,row,contract,regions),judge=judge,limit=550)
    return check_script(v,row,contract,regions)
def editorial_check(row,regions,contract,story,out,judge=ask_text):
    schema=obj({'issues':arr(STR,0,4),'reason':STR})
    v=stage(out,'screenplay_review','Vérifie le film parlé contre les seuls faits autorisés. Refuse invention, éloge gratuit, répétition, absence de surprise, détail visuel non décrit, ou action qui ne démontre pas la promesse. Ne demande pas de rajouter des faits absents du dossier. '+compact({'facts':dossier(row,regions),'contract':contract,'story':story}),schema,lambda x:need(bool(x['reason'].strip()),'Critique vide'),judge=judge,limit=300)
    return v
