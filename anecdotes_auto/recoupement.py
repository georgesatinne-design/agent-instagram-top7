"""Recouper des noms de baptême dans des paragraphes institutionnels bilingues."""
import re
from bs4 import BeautifulSoup
from urllib.parse import urlparse

NAME = r'([A-Z][a-z]+(?: [A-Z][a-z]+){0,2})'
QUOTE = r'[“«"]\s*'+NAME+r'[.,]?\s*[”»"]'
MISSION = r'(Apollo \d{1,2})'
DATE = r'\b(19\d{2}|20\d{2})\b'
ROLES = [
    re.compile(r'named the '+MISSION+r' command module '+QUOTE+
               r'[,]? and the lunar module,? '+QUOTE+r'[.]?$'),
    re.compile(r'(?:baptisé|nommé) le module de commande (?:d’|de )'+MISSION+
               ' '+QUOTE+r' et le module lunaire '+QUOTE+r'[.]?$')
]
LUNAR = re.compile(r'(?:crew to name|crew named) the lunar module '+QUOTE+
                   r'\s*The (Apollo) command module was (?:labeled|named) '+QUOTE+
                   r'(?: after [^.!?]{1,60})?[.]?$')


def parse(line, context, url, now):
    from .evenements import event, DOUBT, key
    host = urlparse(url).hostname
    if not context or host not in ('schulzmuseum.org','www.nasa.gov'):
        return
    if DOUBT.search(key(line+' '+context).replace("moon's","moon")):
        return
    years = set(re.findall(DATE,context))
    if len(years)!=1:
        return
    year = int(years.pop())
    match = next((p.search(line) for p in ROLES if p.search(line)),None)
    if match and line.startswith(('The following year, NASA astronauts ', 'L’année suivante, les astronautes ')):
        mission, command, lunar = match.groups()
        if 'NASA' not in context or lunar not in context:
            return
        year += 1
    else:
        pair = LUNAR.search(line)
        missions = set(re.findall(MISSION,context))
        if not pair or len(missions)!=1 or not context.startswith('In ') or 'astronauts' not in context:
            return
        lunar, program, command = pair.groups()
        mission = missions.pop()
        if not mission.startswith(program+' ') or not line.startswith('The mission '):
            return
    if year>now.year or lunar==command:
        return
    f = event('BAPTEME',mission,command,lunar,year,line,url,'',now)
    f['preuve_structuree']['contexte_bd'] = context
    f.update(hook=f'Que faisaient {command} et {lunar} dans l’espace ?',
             detail=f'Ces deux noms ont voyagé ensemble en {year}, lors de la mission {mission}.',
             question='Quel duo de BD aurais-tu choisi pour cette mission ?')
    return f


def paragraphes(html,url,now):
    from .evenements import sha
    from .decouverte_directe import sentences
    soup = BeautifulSoup(html,'html.parser')
    for node in soup.select('nav,aside,footer,blockquote,form,script,style'):
        node.decompose()
    seen = set()
    for block in soup.select('p')[:250]:
        if not re.search('module|named|baptisé',block.get_text()):
            continue
        lines = sentences(str(block))
        for i, context in enumerate(lines):
            for j in (i+1,i+2):
                for size in (1,2):
                    line = '. '.join(lines[j:j+size])
                    if not line or len(line)>300 or (context,line) in seen:
                        continue
                    seen.add((context,line))
                    f = parse(line,context,url,now)
                    if f:
                        f['empreinte_page_sha256'] = sha(html)
                        yield f
