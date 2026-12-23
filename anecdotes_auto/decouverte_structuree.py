"""Découverte automatique à partir de relations documentées, pas d'IA facturable.

Wikidata sert UNIQUEMENT d'index de recherche. Une relation n'est promue que
si une page institutionnelle autorisée confirme explicitement les deux noms,
la relation et le créateur. Aucune phrase de la source n'est republiée.
"""
from __future__ import annotations
import datetime as dt
import hashlib
import re
import unicodedata
from urllib.parse import urlparse
from bs4 import BeautifulSoup
import requests
from .catalogue import STATE, ROOT, read, write, valid_url, valid_fact, normalized

ENDPOINT='https://query.wikidata.org/sparql'
UA='IllyaderaEditorial/1.0 (https://github.com/georgesatinne-design/agent-instagram-top7)'
MAX_FACTS=3
MAX_PAGES=8

QUERY="""SELECT DISTINCT ?item ?itemLabel ?target ?targetLabel ?creator ?creatorLabel ?ref ?prop WHERE {
  { SELECT DISTINCT ?item ?target ?creator ?ref ?prop WHERE {
  {
    ?item wdt:P31 wd:Q1114461; wdt:P170 ?creator; p:P138 ?claim.
    ?claim ps:P138 ?target; prov:wasDerivedFrom/pr:P854 ?ref.
    ?target wdt:P31 wd:Q5.
    BIND("P138" AS ?prop)
  } UNION {
    VALUES ?type { wd:Q1004 wd:Q14406742 }
    ?item wdt:P31 ?type; wdt:P170 ?creator; p:P144 ?claim.
    ?claim ps:P144 ?target; prov:wasDerivedFrom/pr:P854 ?ref.
    BIND("P144" AS ?prop)
  }
  ?creator wdt:P31 wd:Q5.
  FILTER NOT EXISTS { ?claim wikibase:rank wikibase:DeprecatedRank }
  FILTER(REGEX(STR(?ref), "^https://(www[.])?(citebd[.]org|cbbd[.]be|bnf[.]fr|catalogue[.]bnf[.]fr|loc[.]gov|schulzmuseum[.]org|tezukaosamu[.]net|tintin[.]com|institut-goscinny[.]org|dargaud[.]com|dupuis[.]com|urban-comics[.]com|editions-delcourt[.]fr|si[.]edu)/"))
  } ORDER BY ?item ?target ?ref ?creator ?prop LIMIT 60 OFFSET %d }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "fr,en". }
} ORDER BY ?item ?target ?ref ?creator ?prop"""

def focused_query(prop):
    """Réduire le coût après un délai dépassé sans ajouter une requête."""
    if prop not in ('P138','P144'):return QUERY
    prefix,branches=QUERY.split('  {\n    ?item',1)
    first,rest=branches.split('  } UNION {',1)
    second,suffix=rest.split('  }\n  ?creator',1)
    branch='\n    ?item'+first if prop=='P138' else second
    return prefix+'  {'+branch+'  }\n  ?creator'+suffix


def label(value):
    if not isinstance(value,str):return ''
    value=' '.join(value.split())
    # No instructions, markup, numeric-only IDs or ambiguous short anchors.
    if not 4<=len(value)<=65 or not re.fullmatch(r"[\w\s'’ .,&()!?:\-–]+",value):return ''
    if re.fullmatch(r'Q\d+',value) or not any(c.isalpha() for c in value):return ''
    return value

def entity_id(url):
    m=re.fullmatch(r'https?://www\.wikidata\.org/entity/(Q[1-9]\d*)',url or '')
    return m.group(1) if m else ''

def fold(s):
    return ' '.join(normalized(s).replace('’',"'").split())

def explicit_relation(html,subject,target,creator,prop):
    # Restrict to editorial paragraphs; never treat navigation, scripts,
    # comments, unrelated co-occurrences or lists as a factual assertion.
    soup=BeautifulSoup(html,'html.parser')
    for tag in soup(['script','style','nav','footer','header','aside','form','noscript']):tag.decompose()
    blocks=soup.select('article p, main p')
    if not blocks:blocks=soup.select('p')
    sentences=[]
    for p in blocks:
        for sentence in re.split(r'(?<=[.!?])\s+(?=[A-ZÀ-ÖØ-Þ])',p.get_text(' ',strip=True)):
            s=fold(sentence)
            if 12<=len(s)<=450:sentences.append(s)
    a,b,c=map(fold,(subject,target,creator))
    def anchor(x):return r'(?<!\w)'+re.escape(x)+r'(?!\w)'
    # Short exact positive relations only. No inference from approximate mentions.
    verbs={'P138':r"(?:was named after|is named after|takes its name from|tire son nom de|doit son nom a|a ete nomme d'apres)",
           'P144':r"(?:was based on|is based on|is an adaptation of|adapte|est une adaptation de)"}
    if prop not in verbs:return None
    relation=re.compile(anchor(a)+r'\s+'+verbs[prop]+r'\s+(?:the\s+|le\s+|la\s+)?'+anchor(b))
    # The creator must be explicit, not simply present on the same page.
    creation=re.compile(anchor(a)+r'\s+(?:was created by|was written by|created by|written by|a ete cree par|a ete creee par|est signe par|est signee par)\s+'+anchor(c))
    inverse=re.compile(anchor(c)+r'\s+(?:created|wrote|a cree|a ecrit)\s+'+anchor(a))
    uncertain=re.compile(r"\b(?:not|never|perhaps|possibly|supposedly|allegedly|rumor|rumeur|peut-etre|probablement|hypothese|jamais|aurait|serait|contrairement|incorrect|faux|mythe|legende|nie|dementi)\b|\bn[' ]|\bne\s|\bpas\b|\?")
    relevant=[s for s in sentences if anchor(a) and re.search(anchor(a),s) and (re.search(anchor(b),s) or re.search(anchor(c),s))]
    if any(uncertain.search(s) for s in relevant):return None
    evidence=[s for s in relevant if relation.search(s)]
    creators=[s for s in relevant if creation.search(s) or inverse.search(s)]
    if not evidence or not creators:return None
    return hashlib.sha256((evidence[0]+'|'+creators[0]).encode()).hexdigest()

def binding(row,key):
    field=row.get(key) if isinstance(row,dict) else None
    value=field.get('value') if isinstance(field,dict) else None
    return value if isinstance(value,str) else ''


def fact_from_row(row,html,now):
    def value(k):return binding(row,k)
    subject,target,creator=map(label,(value('itemLabel'),value('targetLabel'),value('creatorLabel')))
    ids=[entity_id(value(k)) for k in ('item','target','creator')]
    url=value('ref');prop=value('prop')
    if not all((subject,target,creator,*ids)) or len(set(ids))!=3 or not valid_url(url):return None
    if len({fold(subject),fold(target),fold(creator)})!=3:return None
    evidence=explicit_relation(html,subject,target,creator,prop)
    if not evidence:return None
    if prop=='P138':
        hook=f"D'où vient le nom de {subject} ?"
        fait=f"Le personnage {subject} tient son nom de {target}."
        contexte=f"Ce personnage a été créé par {creator}."
        detail=f"C'est le nom de {subject} qui renvoie à {target} ; rien ne permet ici d'affirmer que son apparence s'en inspire."
        question="Quel autre nom de personnage t'intrigue ?"
        theme='PERSONNAGES'
    elif prop=='P144':
        hook=f"Et si {subject} venait d'une autre œuvre ?"
        fait=f"« {subject} » est une adaptation de « {target} »."
        contexte=f"Le créateur de cette bande dessinée est {creator}."
        detail=f"Pour remonter à l'origine de cette BD, il faut donc retrouver « {target} » et comparer les deux œuvres."
        question="Préfères-tu découvrir une adaptation ou son œuvre d'origine ?"
        theme='COULISSES'
    else:return None
    slug=re.sub(r'[^a-z0-9]+','-',fold(subject)).strip('-')[:38]
    fact={'id':f'archive-{ids[0].lower()}-{prop.lower()}-{ids[1].lower()}',
          'topic':slug or ids[0].lower(),'theme':theme,'hook':hook,'fait':fait,
          'contexte':contexte,'detail':detail,'question':question,
          'transition':'Revenons à l’origine de cette création…','url_source':url,
          'preuve_courte':f'Relation {prop} : {subject} / {target} ; créateur {creator} ; deux assertions explicites dans la source.',
          'type_preuve':'SOURCE_INSTITUTIONNELLE_CORROBOREE',
          'controle_editorial':'RELATION_ET_CREATEUR_CONFIRMES_PAR_ARCHIVE',
          'controle_date_utc':now.isoformat(),'empreinte_page_sha256':hashlib.sha256(html.encode()).hexdigest(),
          'preuve_structuree':{'item':ids[0],'target':ids[1],'creator':ids[2],
                              'propriete':prop,'empreinte_assertions':evidence,
                              'subject_label':subject,'target_label':target,'creator_label':creator}}
    return fact if valid_fact(fact) else None

def scenes_for(fact):
    """Trois recherches distinctes, exclusivement ancrées dans les noms prouvés."""
    meta=fact.get('preuve_structuree') or {}
    if meta.get('mode')=='EVENEMENT':
        if not valid_fact(fact):return None
        if meta['propriete']=='DEBUT':
            a,b=meta['subject_label'],meta['target_label']
            return [(1,'L’ŒUVRE',a+' comic strip manga',(a,),('comic','manga','bande dessinee','illustration')),
                    (3,'LE JOURNAL - CONTEXTE',b+' newspaper magazine',(b,),('newspaper','magazine','journal','periodical')),
                    (4,'UNE AUTRE ARCHIVE',a+' original drawing comic',(a,),('comic','manga','illustration','drawing'))]
        if meta['propriete']=='LETTRE':
            a,b=meta['subject_label'],meta['target_label']
            return [(1,'EXPÉDITEUR',a+' cartoonist portrait',(a,),('portrait','cartoonist')),
                    (3,'DESTINATAIRE',b+' cartoonist portrait',(b,),('portrait','cartoonist')),
                    (4,'CORRESPONDANCE',a+' '+b+' letter',(a,),(b,))]
        return [(page,role,name+' '+term,(name,),('comic','manga','bande dessinee','illustration','portrait','cartoonist','dessinateur'))
                for page,role,name,term in [(1,'LE SUJET',meta['subject_label'],'comics'),
                    (3,'LE CONTEXTE',meta['target_label'],'illustration'),
                    (4,'LE DÉTAIL',meta['complement'],'comics')]]
    a,b,c=map(label,(meta.get('subject_label'),meta.get('target_label'),meta.get('creator_label')))
    if not all((a,b,c)) or fact.get('type_preuve')!='SOURCE_INSTITUTIONNELLE_CORROBOREE':return None
    # Les recherches restent soumises aux contrôles de licence et de pertinence.
    return [(1,'LE PERSONNAGE OU L’ŒUVRE',a+' comic illustration statue',(a,),('comic','manga','bande dessinee','statue','illustration')),
            (3,'LE CRÉATEUR',c+' cartoonist portrait',(c,),('portrait','cartoonist','mangaka','dessinateur','author')),
            (4,'L’ORIGINE DU RÉCIT',b+' '+('portrait' if meta.get('propriete')=='P138' else 'illustration'),(b,),('portrait','illustration','book','livre','photograph'))]

def enrich(*,session=None,now=None,root=None,state=None,fetch_html=None):
    """Au plus une requête SPARQL et huit pages par jour, réserve documentaire bornée."""
    from .decouverte import html_get
    from .storytelling import editorial_eligible as editorial_base
    from .politique_editoriale import accepte
    def editorial_eligible(f):return editorial_base(f) and accepte(f)
    from .catalogue import independent_proofs,curated_proofs
    from .preuves_persistantes import load_pending,remember,corroborate
    session=session or requests.Session();now=now or dt.datetime.now(dt.timezone.utc)
    root=ROOT if root is None else root;state=STATE if state is None else state
    fetch_html=fetch_html or html_get
    path=state/'decouvertes.json';cursor_path=state/'decouverte_structuree_rapport.json'
    previous=read(cursor_path,{}) or {}
    if not isinstance(previous,dict):previous={}
    if previous.get('jour')==now.date().isoformat() and previous.get('objectif_nouveaux')==30:
        if previous.get('statut')!='INDEX_INDISPONIBLE':return previous
        try:
            last=dt.datetime.fromisoformat(previous['tentative_utc'])
            if dt.timedelta(0)<=now-last<dt.timedelta(hours=4):return previous
        except (KeyError,ValueError,TypeError):pass
    old=(read(path,{}) or {}).get('faits',[])
    existing={f['id']:f for f in old if valid_fact(f)}
    seed=(read(root/'banque_initiale.json',{}) or {}).get('faits',[])
    registry=read(state/'programmes.json',{}) or {}
    used={r.get('fact_id') for r in registry.values() if isinstance(r,dict) and r.get('etat') in
          ('PROGRAMME','EN_ATTENTE','EN_ATTENTE_MAJ','EXPIRE_INCERTAIN')}
    unused=sum(editorial_eligible(f) and f['id'] not in used for f in [*seed,*[f for f in existing.values() if independent_proofs(f)]])
    new_unused=sum(editorial_eligible(f) and f['id'] not in used and independent_proofs(f) for f in existing.values())
    curated_unused=sum(editorial_eligible(f) and f['id'] not in used and valid_fact(f) and curated_proofs(f) for f in seed)
    import preparation_privee as prive
    if prive.active():
        from .reserve_privee import disponibles
        libres=list(disponibles([*seed,*existing.values()],used,root=state.parent))
        unused=len(libres)
        new_unused=sum(independent_proofs(f) for f in libres)
        curated_unused=sum(curated_proofs(f) for f in libres)
    prop='ENSEMBLE'
    if previous.get('cause_index') in ('ReadTimeout','Timeout'):
        prop='P144' if previous.get('requete')=='P138' else 'P138'
    cursor=previous.get('offset_suivant',0) if previous.get('requete','ENSEMBLE')==prop else 0
    offset=max(0,cursor)%600 if type(cursor) is int else 0
    result={'jour':now.date().isoformat(),'tentative_utc':now.isoformat(),'nouveaux':0,'pages':0,'offset_suivant':offset,'faits_inutilises':unused,'nouveaux_doublement_confirmes_inutilises':new_unused,'objectif_nouveaux':30,'nouveaux_recoupes_editorialement_inutilises':curated_unused}
    result.update(requete=prop,accessibles=0,candidats=0,rejets={})
    def reject(cause):
        result['rejets'][cause]=result['rejets'].get(cause,0)+1
    # Ne pas stocker de milliers de textes. La recherche reprend sous le seuil.
    if (new_unused if prive.active() else new_unused+curated_unused)>=30:
        result['statut']='RESERVE_SUFFISANTE';write(cursor_path,result);return result
    if not prive.active() and len(existing)>=250:
        result['statut']='PLAFOND_ARCHIVE_A_CONTROLER';write(cursor_path,result);return result
    try:
        response=session.get(ENDPOINT,params={'query':focused_query(prop)%offset,'format':'json'},headers={'User-Agent':UA,'Accept':'application/sparql-results+json'},timeout=22)
        response.raise_for_status()
        rows=response.json()['results']['bindings']
        if not isinstance(rows,list):raise ValueError('Résultat non structuré')
    except (requests.RequestException,ValueError,KeyError,TypeError) as exc:
        result['statut']='INDEX_INDISPONIBLE';result['cause_index']=type(exc).__name__;write(cursor_path,result);return result
    # Les pistes non corroborées restent hors de la banque publiable.
    pending_path=state/'preuves_candidates.json'
    pending=load_pending(read(pending_path,{}) or {},now)
    cache={};seen={(fold(f.get('fait','')),fold(f.get('contexte',''))) for f in [*seed,*[f for f in existing.values() if independent_proofs(f)]]}
    consumed=0
    for row in rows[:60]:
        if result['nouveaux']>=MAX_FACTS:break
        consumed+=1
        if not isinstance(row,dict):continue
        url=binding(row,'ref')
        if not valid_url(url):
            reject('source_non_autorisee')
            continue
        if url not in cache:
            if result['pages']>=MAX_PAGES:
                consumed-=1;break
            result['pages']+=1
            try:cache[url]=fetch_html(url,session,12)
            except (requests.RequestException,ValueError,KeyError) as exc:
                reject(type(exc).__name__)
                cache[url]=''
            if cache[url]:result['accessibles']+=1
        if not cache[url]:continue
        fact=fact_from_row(row,cache[url],now)
        if not fact:
            reject('assertions_non_confirmees')
            continue
        result['candidats']+=1
        if fact['id'] in existing and independent_proofs(existing[fact['id']]):
            reject('deja_connu')
            continue
        key=(fold(fact['fait']),fold(fact['contexte']))
        if key in seen:continue
        remember(pending,fact)
        if prive.active():write(pending_path,pending)
        confirmed=corroborate(pending[fact['id']],now)
        if confirmed is None:continue
        existing[fact['id']]=confirmed;seen.add(key);result['nouveaux']+=1
        pending.pop(fact['id'],None)
        if prive.active():
            write(path,{'faits':list(existing.values())})
            write(pending_path,pending)
    write(pending_path,pending)
    result['pistes_en_attente']=len(pending)
    # Ne pas sauter les lignes non examinées lorsque le budget de pages est atteint.
    result['offset_suivant']=(offset+consumed)%600 if consumed<len(rows) or len(rows)>=60 else 0
    result['statut']='TERMINE'
    if result['nouveaux']:write(path,{'faits':list(existing.values())})
    result['nouveaux_doublement_confirmes_inutilises']=sum(independent_proofs(f) for f in disponibles([*seed,*existing.values()],used,root=state.parent)) if prive.active() else sum(editorial_eligible(f) and f['id'] not in used and independent_proofs(f) for f in existing.values())
    write(cursor_path,result)
    return result
