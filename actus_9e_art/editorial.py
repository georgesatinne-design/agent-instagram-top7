"""Garde éditoriale : un fait nouveau, pas un thème de magazine."""
import re,unicodedata
def normal(s):
    return ''.join(c for c in unicodedata.normalize('NFKD',s.lower()) if not unicodedata.combining(c))
MAJOR=re.compile(r'\b(laureat[e]?s?|remporte|recompens\w*|decerne|couronne|finalistes?|selection finale|grand prix|crossover|s.acheve|prend fin|se termine|c.est fini|dernier chapitre|nouvelle serie|annonce|devoile|revele|lance|publiera|ouvre|ouverture|exposition|entre au musee|acquisition|adaptation annoncee|record|fermeture|disparition|deces)\b')
REJECT=re.compile(r'\b(interview|entretien|portrait|reportage|le defi de|rencontre avec|president du jury|notre avis|chronique|critique de|selection de lectures|a lire|bon plan|dedicace)\b')
def important(title):
    t=normal(title)
    return bool(MAJOR.search(t) and not REJECT.search(t) and '?' not in t and '«' not in t)
def score(item):
    t=normal(item['title'])
    return (4 if re.search(r'laureat|remporte|recompens|decerne|s.acheve|prend fin|se termine|c.est fini|crossover|record|deces',t) else 3 if re.search(r'finaliste|selection finale|grand prix|annonce|devoile|nouvelle serie',t) else 2)
def brief(title,description,paragraphs):
    """Extraction bornée : une phrase factuelle complète, sans remplissage ni invention."""
    for candidate in [description,*paragraphs[:5]]:
        candidate=' '.join(candidate.split())
        if not candidate or re.search(r'cookie|newsletter|abonnez|javascript|cliquez|notre site|lire la suite',normal(candidate)):continue
        for sentence in re.split(r'(?<=[.!?])\s+',candidate):
            if not 55<=len(sentence)<=230 or not 9<=len(sentence.split())<=38:continue
            if sentence[-1] not in '.!?':continue
            if sentence.endswith('...') or sentence.endswith('…') or sentence==title or '?' in sentence:continue
            if not re.search(r'\b(a|ont|est|sont|sera|seront|ouvre|annonce|devoile|remporte|publie|parait|sort|termine|acheve|reunit|presente|accueille|se tiendra)\b',normal(sentence)):continue
            return sentence
    return None
