"""Garde éditoriale : un fait nouveau, pas un thème de magazine."""
import re,unicodedata
def normal(s):
    return ''.join(c for c in unicodedata.normalize('NFKD',s.lower()) if not unicodedata.combining(c))
MAJOR=re.compile(r'\b(clap de fin|empoche le prix|annonce(nt)? le manga|devoilees|lancement d.une nouvelle collection|confirme|confirmee? pour|annoncee? pour|nomme a la tete|edition inaugurale|collection pour (?:publier|reunir|reediter)|recoit le prix|en lice pour le prix|selection officielle devoile[es]*|fin annoncee|laureat[e]?s?|remporte|vient de recevoir le prix|recompens\w*|decerne|couronne|finalistes?|selection finale|grand prix|crossover|s.acheve|prend fin|se termine|c.est fini|dernier chapitre|nouvelle (?:mini-)?serie|annonce|devoile|revele|lance|publiera|ouvre|ouverture|exposition|entre au musee|acquisition|adaptation annoncee|record|fermeture|disparition|deces)\b')
REJECT=re.compile(r'\b(interview|entretien|portrait|reportage|le defi de|rencontre avec|president du jury|notre avis|chronique|critique de|selection de lectures|a lire|bon plan|dedicace)\b')
def important(title):
    t=normal(title)
    return bool(MAJOR.search(t) and not REJECT.search(t) and '?' not in t and ('«' not in t or re.fullmatch(r'[^«»]+presente l[’\x27]exposition «[^«»]+»',t)))
def score(item):
    t=normal(item['title'])
    return (4 if re.search(r'laureat|remporte|recompens|decerne|s.acheve|prend fin|se termine|c.est fini|crossover|record|deces',t) else 3 if re.search(r'finaliste|selection finale|grand prix|annonce|devoile|nouvelle serie',t) else 2)
def brief(title,description,paragraphs):
    """Extraction bornée : une phrase factuelle complète, sans remplissage ni invention."""
    for candidate in [description,*paragraphs[:5]]:
        candidate=' '.join(candidate.split())
        if not candidate or re.search(r'synopsis|resume du tome|cookie|newsletter|abonnez|javascript|cliquez|notre site|lire la suite',normal(candidate)):continue
        for sentence in re.split(r'(?<=[.!?])\s+',candidate):
            if not 55<=len(sentence)<=230 or not 9<=len(sentence.split())<=38:continue
            if sentence[-1] not in '.!?':continue
            if sentence.endswith('...') or sentence.endswith('…') or sentence==title or '?' in sentence:continue
            if not re.search(r'\b(a|ont|est|sont|sera|seront|ouvre|retrace|vient de recevoir|annonce|devoile|remporte|publie|parait|sort|termine|acheve|reunit|presente|accueille|se tiendra)\b',normal(sentence)):continue
            return sentence
    return None

# Barème documenté, indépendant de la facilité à trouver une photographie.
def editorial_score(item,*,version=4):
    t=normal(item['title']);b=normal(item.get('body',''))
    reasons={}
    rules=[
      ('distinction majeure',35,r'\b(grand prix|laureat\w*|remporte|recompens\w*|palmares)\b'),
      ('fin de serie',35,r'\b(clap de fin|fin annoncee|s.acheve|prend fin|se termine|c.est fini|dernier chapitre)\b'),
      ('evenement de creation',27,r'\b(crossover|nouvelle (?:mini-)?serie|adaptation annoncee|acquisition)\b'),
      ('actualite structurelle',32,r'\b(record|fermeture|fusion|rachat|deces|disparition|loi|reforme)\b'),
      ('selection nationale',30,r'\b(selection officielle|selection finale|finalistes?)\b'),
      ('institution culturelle',18,r'\b(exposition|retrospective|entre au musee|festival|patrimoine)\b'),
      ('annonce concrete',12,r'\b(annonce|devoile|revele|lance|publiera|ouvre|ouverture)\b')]
    if version>=4:
        rules.append(('distinction majeure',35,r'\b(?:recoit|recevoir|obtient|decerne|empoche) (?:le |un )?prix\b'))
    for label,points,pattern in rules:
        if re.search(pattern,t):reasons[label]=points
    if item.get('documents_concordants'):reasons['document cité concordant']=6
    if item.get('recoupements'):reasons['plusieurs rédactions']=5
    if item.get('official'):reasons['source primaire']=6
    if item.get('corroboration_verified'):reasons['confirmation independante']=9
    if re.search(r'\b\d+\b',b):reasons['detail concret']=3
    if re.search(r'\b(annulation|festival bd|grand prix|palmares|selection officielle)\b',t):
        reasons['portée collective']=8
    if re.search(r'\b(extrait|premieres planches|couverture|visuel|teaser)\b',t) and not re.search(r'\b(crossover|nouvelle serie)\b',t):reasons['simple promotion']=-20
    if re.search(r'\b(edition collector|reimpression|reedition|nouveau tome)\b',t):reasons['sortie ordinaire']=-12
    # Une annonce ne cumule pas artificiellement plusieurs catégories majeures.
    base=max((v for k,v in reasons.items() if v>=12),default=0)
    return base+sum(v for k,v in reasons.items() if v<12),reasons

def keywords(s):
    return set(re.findall(r'[a-z0-9]{4,}',normal(s)))-set('cette avec pour dans plus ainsi comme nous vous leur leurs sont sera cette celui celles bande dessinee manga comics roman graphique annonce nouveau nouvelle'.split())

def compose_brief(title,description,paragraphs):
    """Réécriture prudente et gratuite, fondée sur les phrases de la source.
    Réordonner les détails et supprimer le discours promotionnel, sans inventer
    de verbes, dates, noms ou relations. Retourner aussi la preuve textuelle."""
    pool=[]
    for block in [description,*paragraphs[:10]]:
        block=' '.join(str(block or '').split())
        if re.search(r'synopsis|resume du tome|cookie|newsletter|abonnez|javascript|cliquez|notre site|lire la suite',normal(block)):continue
        for raw in re.split(r'(?<=[.!?])\s+',block):
            sentence=raw.strip()
            if '…' in sentence or '...' in sentence:continue
            if sentence and sentence[-1] not in '.!?…' and 55<=len(sentence)<=220:sentence+='.'
            if not 55<=len(sentence)<=230 or not 9<=len(sentence.split())<=38:continue
            if sentence[-1]!='.' or sentence.endswith('...') or sentence==title:continue
            if re.match(r'^(il|elle|ils|elles|ce dernier|cette derniere|celui-ci|celle-ci|en effet|par ailleurs|pour rappel)\b',normal(sentence)):continue
            if not re.search(r'\b(a|ont|est|sont|sera|seront|ouvre|retrace|vient de recevoir|annonce|devoile|remporte|publie|parait|sort|termine|acheve|reunit|presente|accueille|recolte le prix|vient de prendre fin|prendra fin|se terminera|sera remis|se tiendra|figurent|compte|succede|devient|distingu\w*|reten\w*)\b',normal(sentence)):continue
            if re.search(r'\b(incroyable|incontournable|ne manquez pas|decouvrez|on vous|nous vous|immanquable)\b',normal(sentence)):continue
            overlap=len(keywords(title)&keywords(sentence))
            if not overlap:continue
            detail=len(keywords(sentence)-keywords(title))
            rank=3*min(overlap,5)+min(detail,12)+3*bool(re.search(r'\d',sentence))-abs(len(sentence)-140)/50
            if re.search(r'vient de prendre fin|prendra fin|dernier chapitre',normal(sentence)):rank+=25
            if re.search(r'frapper fort|pure experience|au programme|a ne pas manquer',normal(sentence)):continue
            pool.append((rank,sentence,raw))
    if not pool:return None
    _,sentence,raw=max(pool,key=lambda x:x[0])
    # Suppression de connecteurs introductifs purement discursifs.
    cleaned=re.sub(r'^(?:Ainsi|En effet|À noter que|Pour rappel),?\s+','',sentence,flags=re.I)
    cleaned=cleaned[0].upper()+cleaned[1:]
    return {'text':cleaned,'evidence':raw,'method':'extraction factuelle hiérarchisée'}


def rewrite_brief(title,description,paragraphs):
    """Brève sans LLM payant : fait central + détail autonome attesté.
    Chaque segment est lié à une phrase source, sans déduction de dates."""
    # Privilégier la décision ou la date annoncée, avant le synopsis et les rappels.
    for block in paragraphs[:3]:
        for raw in re.split(r'(?<=[.!?])\s+',block):
            sentence=re.sub(r'^En effet, (le |la )',lambda m:m[1].capitalize(),raw.strip())
            if not 54<=len(sentence)<=195 or not sentence.endswith(('.', '!')):continue
            if re.search(r'\b(synopsis|peut-etre|pourrait|rumeur)\b',normal(sentence)):continue
            title_terms=keywords(title)&keywords(sentence)
            ending=re.search(r'vient de prendre fin|vient d.atteindre sa conclusion|va se conclure',normal(sentence))
            date_fin=('fin' in normal(title) and 'viendra achever la serie' in normal(sentence)
                      and re.search(r'\d+ [a-z]+',normal(sentence)))
            remise='prix' in normal(title) and 'sera remis' in normal(sentence)
            if (title_terms and (ending or remise)) or date_fin:
                return dict(text=sentence.rstrip(' .!')+'.',evidence=[raw],method='fait et échéance')
    first=compose_brief(title,description,paragraphs)
    if not first:return None
    text=first['text']
    # Les reformulations sont limitées aux connecteurs et formulations équivalentes.
    transformations=((r'\bva paraître\b','paraîtra'),(r'\bva être publié\b','sera publié'),
                     (r'\bva être publiée\b','sera publiée'),(r'\ba annoncé que\b','a indiqué que'))
    for pattern,replacement in transformations:text=re.sub(pattern,replacement,text,flags=re.I)
    evidence=[first['evidence']]
    if len(text)<145:
        for block in paragraphs[:8]:
            second=compose_brief(title,'',[block])
            if not second or second['evidence']==first['evidence']:continue
            if len(keywords(second['text'])-keywords(text))<3:continue
            if len(text+' '+second['text'])>230:continue
            if len(keywords(text)&keywords(second['text']))<1:continue
            text+=' '+second['text'];evidence.append(second['evidence']);break
    return {'text':text,'evidence':evidence,'method':'brève factuelle réordonnée, reformulations bornées'}
