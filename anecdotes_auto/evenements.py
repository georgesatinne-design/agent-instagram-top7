"""Événements documentés. Les indices incomplets servent uniquement à la recherche."""
import hashlib
import re
from collections import Counter
from .catalogue import normalized

# action explicite, lien au troisième nom, formulation publique, indice de recherche
REGLES = {
    'RETOUR_ECOLE': (None,None,'{a} a étudié à distance.', 'Enseignement par {c}.','correspondence school|correspondence course'),
    'BAPTEME': (None,None,'Le module de commande de la mission {a} portait le nom de {b}.',
                'Le module lunaire, lui, s’appelait {c}.','command module|module de commande'),
    'DEBUT': (None,None,'« {a} » connaît sa première parution.','Le titre qui l’accueille est {c}.','first appeared|first published|debuted|made its debut|premi[eè]re parution|premi[eè]re apparition|paru pour la premi[eè]re fois'),
    'LETTRE': (None,None,'{a} a écrit à {b}.','Les deux correspondants exercent le métier de dessinateur.','letters?|lettres?'),
    'TRANSFORMATION': (r'renamed|a renommé|rebaptise|a rebaptisé',r'to|as|en',
        '{a} a changé le nom de {b}.','Le nouveau nom est {c}.','renomm|rebaptis|renamed|originally called'),
    'CREATION': (r'sketched|a esquissé|a dessiné',r'for the first time in|pour la première fois dans',
        '{a} a dessiné {b} pour la première fois.','Ce premier dessin figure dans {c}.','esquiss|sketch|premier dessin|first drew'),
    'TECHNIQUE': (r'experimented with|a expérimenté|expérimente',r'in|dans|pour',
        '{a} a expérimenté la technique « {b} ».','Cette expérience graphique concerne {c}.','techniqu|experiment|hachur|inking|lithograph|gravure'),
    'COLLABORATION': (r'teamed up with|collaborated with|a collaboré avec|collabore avec',r'on|sur|pour',
        '{a} et {b} ont travaillé ensemble.','Leur collaboration porte sur {c}.','collabor|teamed up|co-created|co-cré'),
    'REFUS': (r'rejected|turned down|a refusé|refuse',r'by|de',
        '{a} a refusé {b}.','Le projet écarté était signé {c}.','reject|refus|censor|censur|turned down'),
    'PARUTION': (r'first serialized|first serialised|a publié en feuilleton pour la première fois',r'in|dans',
        '{a} a publié {b} pour la première fois en feuilleton.','Le récit paraît alors dans {c}.','seriali|feuilleton|first appeared|first published|premiere parution'),
    'INFLUENCE': (r'drew inspiration from|was inspired by|s’est inspiré de|s’est inspirée de',r'for|pour',
        '{a} a puisé son inspiration dans {b}.','Cette influence se retrouve dans {c}.','inspir|influenc'),
    'ARCHIVES': (r'rediscovered|a redécouvert|redécouvre|a retrouvé',r'at|in|dans|chez',
        '{a} a retrouvé {b}.','La découverte a eu lieu dans {c}.','rediscover|retrouv|redecouv|manuscript|original drawings|planches originales'),
    'CORRESPONDANCE': (r'wrote to|sent a letter to|a écrit à|écrit à',r'about|au sujet de|à propos de',
        '{a} a écrit à {b}.','Leur correspondance évoque {c}.','correspond|letter to|lettre|wrote to|ecrit a'),
}
DOMAIN=re.compile(r'\b(?:bande[s]? dessinee[s]?|bd|comics?|cartoonists?|mangas?|mangakas?|dessinateurs?|scenaristes?|comic strips?|planches?|illustrateurs?|graphic novels?)\b')
YEAR=r'(?:18|19|20)\d{2}'
DOUBT=re.compile(r"\b(?:never|not|no|perhaps|rumou?r|allegedly|might|would|possibly|supposedly|probably|pas|jamais|aucun|aucune|ni|aurait|serait|rumeur|legende|mythe|peut-etre|probablement|faux|ne|dementi)\b|\?|n[’']",re.I)
TECH=re.compile(r'gravure|encre|lithograph|aquarelle|trame|collage|impression|inking|watercolou?r|halftone|screen printing|scratchboard|hachure',re.I)
SIGNALS={k:re.compile(v[-1]) for k,v in REGLES.items()}

def key(text):
    return ' '.join(normalized(text).replace('’',"'").split())

def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()

def pattern(action,link):
    name=r"[A-ZÀ-ÖØ-Þ][\w’'.-]*(?: (?:[A-ZÀ-ÖØ-Þ][\w’'.-]*|de|du|des|la|le|of|the|van|von)){0,7}"
    def slot(field):
        return r'(?P<'+field+'>'+name+r')'
    return re.compile(r'^(?:(?:En|In) (?P<before>'+YEAR+r'),? )?'
        r'(?:(?i:Le dessinateur|La dessinatrice|Cartoonist|Manga artist|Le mangaka) )?'
        +slot('a')+r' (?:'+action+r') '+slot('b')+r' (?:'+link+r') '+slot('c')
        +r'(?: (?:en|in) (?P<after>'+YEAR+r'))?$')

PATTERNS={k:pattern(*v[:2]) for k,v in REGLES.items() if v[0]}

# Notices épistolaires : relation orientée, année unique et professions explicites.
PERSON=r"[A-ZÀ-ÖØ-Þ][a-zà-ÿ’'-]+(?: [A-ZÀ-ÖØ-Þ][a-zà-ÿ’'.-]*){1,4}"
ROLE=r"(?i:cartoonist|comic strip artist|comic book artist|dessinateur de BD|dessinatrice de BD)"
LETTERS=[
    re.compile(r"(?i:\bletters?\b) (?P<dates>\([^()]{4,90}\)) (?:written )?by "+ROLE+
               " (?P<a>"+PERSON+") to (?:fellow )?"+ROLE+" (?P<b>"+PERSON+r")(?=[,;.]|$)"),
    re.compile(r"^(?:In|En) (?P<dates>"+YEAR+"),? "+ROLE+" (?P<a>"+PERSON+
               ") (?:wrote to|sent a letter to|a écrit à) (?:fellow |the |la |le )?"+ROLE+
               " (?P<b>"+PERSON+r")$"),
]

def letters(line,url,html,now):
    if DOUBT.search(key(line)):return
    for pattern in LETTERS:
        m=pattern.search(line)
        if not m:continue
        dates=set(re.findall(r'\b'+YEAR+r'\b',m['dates']))
        if len(dates)!=1 or int(next(iter(dates)))>now.year:continue
        a,b=m.group('a','b')
        if key(a)==key(b) or not all(4<=len(n)<=65 for n in (a,b)):continue
        yield event('LETTRE',a,b,'dessinateurs',int(next(iter(dates))),line,url,html,now)

# Deux entités et une année suffisent pour une première parution.
# Chaque assertion doit être explicite sur deux institutions indépendantes.
DEBUT_NOM=r"[A-ZÀ-ÖØ-Þ][\w’'.-]*(?: (?:[A-ZÀ-ÖØ-Þ][\w’'.-]*|de|du|des|la|le|of|the|van|von)){0,7}"
DEBUT_TYPE=r"(?i:comic strip|comic book|manga|bande dessinée|personnage de BD)"
DEBUT_VERB=r"(?i:first appeared|was first published|made its debut|debuted|a paru pour la première fois|est paru pour la première fois|est parue pour la première fois|a fait sa première apparition)"
DEBUT_VENUE=r"(?i:in|dans)"
DEBUT_PREFIX=r"(?:(?i:the|le|la) "+DEBUT_TYPE+r" )?"
DEBUT_TAIL=r"(?P<b>"+DEBUT_NOM+r")"
DEBUT_PATTERNS=[
    re.compile(r"^(?i:in|en) (?P<year>"+YEAR+r"),? "+DEBUT_PREFIX+r"(?P<a>"+DEBUT_NOM+r") "+DEBUT_VERB+r" "+DEBUT_VENUE+r" (?:(?i:the|le|la) )?"+DEBUT_TAIL+r"$"),
    re.compile(r"^"+DEBUT_PREFIX+r"(?P<a>"+DEBUT_NOM+r") "+DEBUT_VERB+r" "+DEBUT_VENUE+r" (?:(?i:the|le|la) )?"+DEBUT_TAIL+r" (?i:in|en) (?P<year>"+YEAR+r")$"),
    re.compile(r"^"+DEBUT_PREFIX+r"(?P<a>"+DEBUT_NOM+r") "+DEBUT_VERB+r" (?i:in|en) (?P<year>"+YEAR+r") "+DEBUT_VENUE+r" (?:(?i:the|le|la) )?"+DEBUT_TAIL+r"$"),
]
def debuts(lines,url,html,now):
    for line in lines:
        if DOUBT.search(key(line)):continue
        clean=' '.join(line.replace("'",'’').translate(str.maketrans('«»“”"','     ')).split())
        for pattern in DEBUT_PATTERNS:
            m=pattern.fullmatch(clean)
            if not m:continue
            a,b=m.group('a','b')
            year=int(m['year'])
            if key(a)==key(b) or not 1800<=year<=now.year or not all(4<=len(n)<=65 for n in (a,b)):continue
            related=[s for s in lines if key(a) in key(s)]
            context=next((s for s in related if DOMAIN.search(key(s))),None)
            if context is None or any(DOUBT.search(key(s)) and key(b) in key(s) for s in related):continue
            item=event('DEBUT',a,b,b,year,line,url,html,now)
            if not DOMAIN.search(key(line)):item['preuve_structuree']['contexte_bd']=context
            yield item
            break

def event(category,a,b,c,year,line,url,html,now):
    meta=dict(mode='EVENEMENT',propriete=category,subject_label=a,target_label=b,
              complement=c,annee=year,empreinte_assertions=sha(key(line)),extrait=line)
    first,second=REGLES[category][2:4]
    return dict(id='evt-'+sha('|'.join(map(key,(category,a,b))))[:24],
        topic=key(a),theme='COULISSES',hook=f'Que se passe-t-il en {year} pour {a} ?',
        fait=first.format(a=a,b=b),contexte=second.format(c=c),
        detail=f'Cet épisode concernant {a} remonte à {year}.',
        question='Quel autre épisode de cette histoire aimerais-tu découvrir ?',
        url_source=url,preuve_courte=line,type_preuve='SOURCE_INSTITUTIONNELLE_CORROBOREE',
        controle_editorial='DIRECT_CANDIDAT',controle_date_utc=now.isoformat(),
        empreinte_page_sha256=sha(html),preuve_structuree=meta)


def scan(lines,url,html,now):
    reasons=Counter()
    signals=Counter()
    candidates=list(debuts(lines,url,html,now))
    if candidates:signals['DEBUT']+=len(candidates)
    hints=[]
    for line in lines:
        raw=key(line)
        types=[k for k,signal in SIGNALS.items() if signal.search(raw)]
        clean=' '.join(line.replace("'",'’').translate(str.maketrans('«»“”"','     ')).split())
        matches=[(k,m) for k,p in PATTERNS.items() if (m:=p.fullmatch(clean))]
        mail=list(letters(line,url,html,now))
        if mail:
            mail=[f for f in mail if not any(DOUBT.search(key(s)) and
                  all(key(f['preuve_structuree'][name]) in key(s) for name in ('subject_label','target_label'))
                  for s in lines)]
            if not mail:
                reasons['assertion_ambigue']+=1
                continue
            signals['LETTRE']+=1
            candidates.extend(mail)
            continue
        if not matches and not types:continue
        signals.update(set(types+[k for k,_ in matches]))
        if DOUBT.search(raw):
            reasons['incertitude_ou_negation']+=1
            continue
        if not matches:
            reasons['relation_incomplete' if re.search(YEAR,line) else 'sans_relation_datee']+=1
            names=list(dict.fromkeys(re.findall(r"\b[A-ZÀ-ÖØ-Þ][a-zà-ÿ’'-]+(?: [A-ZÀ-ÖØ-Þ][a-zà-ÿ’'-]+){1,3}\b",line)))
            if DOMAIN.search(raw) and len(names)>=2 and re.search(YEAR,line):
                hints.append(dict(noms=names[:2],categorie=types[0],empreinte=sha(line)))
            continue
        for category,m in matches:
            a,b,c=m.group('a','b','c')
            year=int(m['before'] or m['after'] or 0)
            if not 1800<=year<=now.year or (m['before'] and m['after']):
                reasons['date_invalide_ou_ambigue']+=1
                continue
            if len(set(map(key,(a,b,c))))!=3 or not all(4<=len(n)<=65 for n in (a,b,c)):
                reasons['noms_ambigus']+=1
                continue
            related=[key(s) for s in lines if key(a) in key(s) and key(b) in key(s)]
            if not any(DOMAIN.search(s) for s in related):
                reasons['lien_bd_non_etabli']+=1
                continue
            if any(DOUBT.search(s) for s in related) or (category=='TECHNIQUE' and not TECH.search(b)):
                reasons['assertion_ambigue']+=1
                continue
            candidate=event(category,a,b,c,year,line,url,html,now)
            if not DOMAIN.search(raw):
                candidate['preuve_structuree']['contexte_bd']=next(s for s in lines if key(s) in related and DOMAIN.search(key(s)))
            candidates.append(candidate)
    return candidates,dict(signaux=dict(signals),rejets=dict(reasons),indices=hints[:3])

def supports(fact,excerpt,context=None):
    """Les champs narratifs doivent être reproductibles depuis chaque preuve."""
    import datetime as dt
    if not isinstance(excerpt,str) or not 12<=len(excerpt)<=300:return False
    lines=[excerpt]
    if context is not None:
        if not isinstance(context,str) or not 12<=len(context)<=300:return False
        lines.append(context)
    try:stamp=dt.datetime.fromisoformat(fact['controle_date_utc'])
    except (TypeError,KeyError,ValueError):return False
    if fact.get('preuve_structuree',{}).get('propriete')=='RETOUR_ECOLE':
        from .parcours import episodes
        return any(all(row[k]==fact.get(k) for k in ('id','hook','fait','contexte','detail','question'))
                   and all(row['preuve_structuree'][k]==fact['preuve_structuree'].get(k)
                           for k in ('subject_label','target_label','annee','complement'))
                   for row in episodes(excerpt,context,fact['url_source'],stamp))
    if fact.get('preuve_structuree',{}).get('propriete')=='BAPTEME':
        from .recoupement import parse
        row=parse(excerpt,context,fact['url_source'],stamp)
        return bool(row and all(row[k]==fact.get(k) for k in ('id','hook','fait','contexte','detail','question'))
                    and all(row['preuve_structuree'][k]==fact['preuve_structuree'].get(k)
                            for k in ('subject_label','target_label','annee','complement')))
    rows,_=scan(lines,fact['url_source'],'',stamp)
    return any(row['preuve_courte']==excerpt and all(row[k]==fact.get(k)
               for k in ('id','hook','fait','contexte','detail','question')) for row in rows)
