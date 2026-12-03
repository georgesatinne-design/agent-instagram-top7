"""A single audiovisual screenplay with explicit factual support.
The model writes and directs a scene, not a set of word labels. All available
actions refer to real source images or explicitly identified documentary text.
"""
import json,re
from pathlib import Path
from reel_factory_media import need
from reel_voice_language import tokens
from reel_recovery import atomic
from reel_cinema_text_model import ask_text
from reel_director_staged import obj,arr,enum,STR,compact,stage
from reel_editorial_portfolio import classify
STOP=set('avec pour dans cette comme plus leur leurs sont elle elles nous vous alors mais même quand aussi celui celle tout tous sans entre dont'.split())
def terms(t):return {w for w in tokens(t) if len(w)>=4 and w not in STOP}
def clip(s,n=500):return str(s)[:n]
def genre(row):
    x=row['id'].split('-')[0]
    if x in ('saphir','astro','blackjack','phoenix','hokusai','naruto','manga','dragon','one','tezuka','sailor','demon'):return 'MANGA'
    if x in ('superman','spiderman','wonderwoman','peanuts','krazykat','yellowkid','mccay','verbeek','little','batman','urban'):return 'COMICS'
    return 'BD'
def build_dossier(row,regions):
    claims={}
    for k in ('fait','contexte','detail'):
        if row['seed'].get(k):claims['F'+str(len(claims)+1)]={'text':row['seed'][k],'source':'editorial_notice'}
    region_claim={}
    for key,r in regions.items():
        ids=[]
        for c in r['claims']:
            cid=next((k for k,v in claims.items() if v['text']==c),None)
            if cid is None:
                cid='F'+str(len(claims)+1);claims[cid]={'text':c,'source':'annotated_archive'}
            ids.append(cid)
        region_claim[key]=ids
    return claims,region_claim
def catalog(row,regions):
    claims,rc=build_dossier(row,regions);shots={}
    def add(kind,description,**kw):
        ident='S'+str(len(shots)+1);shots[ident]={'kind':kind,'description':description,**kw};return ident
    # A contextual picture is clearly distinct from primary visual proof.
    for a in row['archives'][:4]:
        add('context',clip(a['description'],160),asset=a['id'],claims=list(claims)[:3])
    for key,r in regions.items():
        add('detail','Détail original : '+clip(' / '.join(r['claims']),180),asset=r['asset'],region=key,claims=rc[key])
    # Choose the smallest documented reversible detail and the largest
    # documented reversible view. Model cannot waive the actual transformation.
    turns=[(k,r) for k,r in regions.items() if r['rotatable'] and re.search(r'retourn|révers|envers|180',' '.join(r['claims']),re.I)]
    if turns:
        area=lambda x:(x[1]['crop'][2]-x[1]['crop'][0])*(x[1]['crop'][3]-x[1]['crop'][1])
        small=min(turns,key=area);large=max(turns,key=area)
        for key,r in [small]+([large] if large[0]!=small[0] else []):
            for mode in ('rotate','result','dual'):
                add(mode,{'rotate':'Faire tourner le dessin original à 180°','result':'Garder le résultat retourné en grand','dual':'Comparer les deux lectures du même dessin'}[mode],asset=r['asset'],region=key,claims=rc[key])
    # Documentary text is not a fake screenshot or invented visual proof.
    # A model may choose a short exact extract from a documented claim and
    # construct a relationship or numerical explanation with it.
    if not turns:
        for cid,c in list(claims.items())[:3]:
            add('document','Expliquer le fait par un extrait documentaire explicitement signalé',claims=[cid])
    return claims,shots
def source_text(row,claims):
    return compact({'facts':{k:v['text'] for k,v in claims.items()},'sources':[{'id':x['id'],'text':clip(x['text'],400)} for x in row['records'][:4]]})
def spoken_anchor(text,anchor):
    w=tokens(text);q=tokens(anchor)
    return bool(q) and any(w[i:i+len(q)]==q for i in range(len(w)-len(q)+1))
def literal_span(text,source):
    return spoken_anchor(source,text)
def script_schema(shots,claims):
    return obj({'scenes':arr(obj({'voice':STR,'shot':enum(shots),'fact':enum(claims),'intent':STR,'anchor':STR,'left':STR,'right':STR,'relation':STR}),3,9)})
def validate(raw,row,claims,shots):
    scenes=raw['scenes'];need(3<=len(scenes)<=9,'Écrire 3 à 9 scènes')
    total=sum(len(tokens(x['voice'])) for x in scenes);need(22<=total<=170,'Récit oral incomplet ou trop dense')
    seen=set();turns=[];visual=[]
    for i,x in enumerate(scenes):
        text=x['voice'].strip();shot=shots[x['shot']];cid=x['fact'];claim=claims[cid]['text']
        need(3<=len(tokens(text))<=40 and bool(x['intent'].strip()),'Phrase ou intention vide scène '+str(i))
        need(cid in shot['claims'],'Fait incompatible avec la ressource scène '+str(i))
        # Lexical support is not proof of entailment. Independent review remains mandatory.
        need(bool(terms(text)&terms(claim)) or bool(set(tokens(text))&set(tokens(claim))&{'bd','six','deux','un','180'}),'Lien au fait insuffisant scène '+str(i))
        need(not re.search(r'^(saviez-vous|imaginez|attendez la fin|découvrez)',text,re.I),'Accroche passe-partout')
        normalized=tuple(tokens(text));need(normalized not in seen,'Phrase répétée');seen.add(normalized)
        need(not re.search(r'\b[FS]\d+\b',text),'Instruction dans la voix')
        k=shot['kind'];visual.append((k,shot.get('asset'),shot.get('region')))
        if k=='rotate':
            need(spoken_anchor(text,x['anchor']) and re.search(r'retourn|tourn|pivot|invers',x['anchor'],re.I),'La rotation doit être dite dans la scène '+str(i))
            turns.append(i)
        if k=='document':
            # Real relationship labels: short exact spans in the factual dossier,
            # not arbitrary words selected from a sentence or a graphic metaphor.
            need(1<=len(tokens(x['left']))<=6 and 1<=len(tokens(x['right']))<=6 and x['left']!=x['right'],'Deux entités documentées distinctes requises')
            need(all(literal_span(x[z],claim) for z in ('left','right')),'Entité graphique absente de la source')
            need(1<=len(tokens(x['relation']))<=7 and literal_span(x['relation'],claim),'Relation absente de la source')
            need(all(len(x[z])<=44 for z in ('left','right','relation')),'Libellé graphique trop long')
        else:
            need(not any(x[z].strip() for z in ('left','right','relation')),'Graphisme non autorisé sur une archive')
    all_text=' '.join(s['voice'] for s in scenes)
    allowed=' '.join(c['text'] for c in claims.values())+' '+compact(row['records'])
    need(set(re.findall(r'\b(?:1[5-9]\d{2}|20\d{2})\b',all_text))<=set(re.findall(r'\b(?:1[5-9]\d{2}|20\d{2})\b',allowed)),'Date hors sources')
    need(len(set(visual))>=3,'Pas de progression visuelle réelle')
    need(sum(1 for v in visual if v[0]=='document')<=2,'Pas de succession de fiches graphiques')
    if any(v['kind']=='rotate' for v in shots.values()):
        need(turns,'Transformation centrale manquante')
        for i in turns:
            sh=shots[scenes[i]['shot']]
            need(i>0 and any(shots[z['shot']].get('region')==sh['region'] and shots[z['shot']]['kind']=='detail' for z in scenes[:i]),'Montrer le même dessin avant sa rotation')
            need(any(shots[z['shot']].get('region')==sh['region'] and shots[z['shot']]['kind'] in ('result','dual') for z in scenes[i+1:]),'Montrer la nouvelle lecture après la rotation')
    else:
        need(any(v[0] in ('detail','document') for v in visual),'Photographies de contexte seules interdites')
        need(not all(v[0] in ('context','document') for v in visual) or len({v for v in visual if v[0]=='document'})>=1,'Aucune explication documentaire')
    return {'genre':genre(row),'narration':all_text,'scenes':scenes,'facts':claims,'shots':shots,'sources':row['records'],'publication_allowed':False}
def write(row,regions,out,judge=ask_text,feedback=''):
    claims,shots=catalog(row,regions);need(shots and row['records'],'Pas de ressource documentaire')
    schema=script_schema(list(shots),list(claims))
    view={k:{'action':v['kind'],'what':v['description'],'facts':v['claims'],'region':v.get('region','')} for k,v in shots.items()}
    prompt="""Écris ET réalise un Reel français de BD/manga/comics. Un film, pas une présentation. Ouverture : un fait qui pique la curiosité immédiatement, image visible dès la première seconde. Récompense tôt, détails successifs qui changent ce que le spectateur comprend, dénouement qui tient la promesse, aucune introduction, aucun appel à s'abonner. Préfère des phrases parlées naturelles; varie les longueurs et les respirations. Chaque scène a un rôle différent. La preuve doit rester lisible, le rythme vient du sens, pas d'un zoom gratuit.
Choisis les actions disponibles et écris les paroles en même temps. Ne prétends jamais qu'une photo de contexte prouve une relation historique. Pour une rotation, une scène montre le détail, une scène prononce le verbe qui le fait tourner (anchor = ce verbe), une scène montre et explique la nouvelle lecture; la planche générale peut enrichir la découverte. Pour une planche narrative, lis les cases originales dans l'ordre des événements, montre le détail de chaque rebondissement. Pour une relation documentaire, indique left, right, relation : trois courts extraits EXACTS du même fait, qui expriment deux entités et leur lien, pas des mots vagues. Pour toute autre scène, ces trois champs sont vides; anchor vide sauf rotation. Chaque scène = voice prononcée, shot ID, fact ID, intent (pourquoi le spectateur doit voir cela). 3 à 9 scènes, environ 45–110 mots, adapte à l'histoire. Pas d'invention, de dates hors source, de répétition, d'éloge gratuit. Identifie le sujet ou l'œuvre dès que naturel. Ne fais pas de plan en dehors du JSON.
Dossier : """+source_text(row,claims)+'\nActions : '+compact(view)
    if feedback:prompt+='\nRéécriture de fond : '+feedback[:1000]
    raw=stage(out,'audiovisual_screenplay',prompt,schema,lambda x:validate(x,row,claims,shots),judge=judge,limit=1100)
    return validate(raw,row,claims,shots)
