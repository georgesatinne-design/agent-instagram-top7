"""Mémoire de prospection. Une piste n'est jamais un fait ni une autorisation."""
import datetime as dt
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlparse

from media_integrite import atomic_bytes

ROOT = Path(__file__).resolve().parents[1]
FILE = ROOT / 'anecdotes_state' / 'autonomie.json'


def age(now, stamp):
    try:
        seconds = (now - dt.datetime.fromisoformat(stamp)).total_seconds()
        return seconds / 3600 if seconds >= 0 else float('inf')
    except (TypeError, ValueError, OverflowError):
        return float('inf')


def safe(url):
    try:
        if not isinstance(url, str) or len(url) > 550 or re.search(r'[\s\\#]', url):
            return False
        p = urlparse(url)
        return bool(p.scheme == 'https' and p.hostname and '@' not in p.netloc
                    and p.port in (None, 443) and not re.search(
                        r'(?:token|signature|session|secret|auth|key|password|email)=', p.query, re.I))
    except ValueError:
        return False


def valid(kind, url):
    if not safe(url):
        return False
    p = urlparse(url)
    if kind == 'ACTUS':
        from actus_9e_art.collecte import allowed
        return allowed(url)
    if kind == 'DOCUMENTS':
        from anecdotes_auto.decouverte import documentary_url
        return documentary_url(url)
    if kind == 'BD':
        return p.hostname in ('www.bdzoom.com', 'bdzoom.com') and 'zoom-sur-les-meilleures-ventes-de-bd-du-' in p.path
    if kind == 'MANGA':
        return p.hostname in ('actualitte.com', 'www.actualitte.com') and bool(
            re.search(r'^/article/\d+/meilleures-ventes/', p.path))
    if kind in ('COMICS_HEBDO',):
        from comics_sources_periodiques import MDCU_LISTINGS
        return p.hostname in {urlparse(x).hostname for x in MDCU_LISTINGS} and 'vente' in p.path.lower()
    return False


class Memory:
    def __init__(self, path=FILE, now=None):
        self.path = Path(path)
        self.now = now or dt.datetime.now(dt.timezone.utc)
        try:
            raw = json.loads(self.path.read_text(encoding='utf8'))
        except (ValueError, OSError):
            raw = {}
        raw = raw if isinstance(raw, dict) else {}
        self.data = {}
        for field in ('sources', 'liens', 'actions', 'objectifs'):
            entries = raw.get(field)
            self.data[field] = {k:v for k,v in entries.items() if isinstance(v, dict) or (field=='objectifs' and isinstance(v,str))} if isinstance(entries, dict) else {}

        for field in ('sources','liens','actions','objectifs'):
            for key in list(self.data[field]):
                if key.startswith('COMICS_') and not re.match(r'^COMICS_HEBDO(?:$|[:@])',key):
                    del self.data[field][key]
        if isinstance(raw.get('historique_atelier'),dict):
            self.data['historique_atelier']=raw['historique_atelier']

    def save(self):
        for field, cap in [('liens', 350), ('sources', 180), ('actions', 100)]:
            rows = sorted(self.data[field].items(), key=lambda pair: age(self.now, pair[1].get('date')))
            # Conserver la référence détenue par le superviseur entre deux sauvegardes.
            self.data[field].clear()
            self.data[field].update(rows[:cap])
        self.path.parent.mkdir(parents=True, exist_ok=True)
        atomic_bytes(self.path, (json.dumps(self.data, ensure_ascii=False, sort_keys=True, indent=2)+'\n').encode())

    def observe(self, kind, url, outcome):
        if not safe(url):
            return
        key = kind + ':' + urlparse(url).hostname
        rec = self.data['sources'].setdefault(key, {})
        # Fenêtre glissante, sans pénalisation définitive d'un fournisseur.
        history = rec.get('historique', '')
        if not isinstance(history,str) or age(self.now,rec.get('date')) > 24*14:
            history = ''
        rec.update(date=self.now.isoformat(), historique=(history + outcome)[-12:])

    def score(self, kind, url):
        if not safe(url):
            return -100
        rec = self.data['sources'].get(kind+':'+urlparse(url).hostname, {})
        h = rec.get('historique')
        if not isinstance(h,str) or age(self.now,rec.get('date')) >= 72:
            return 0
        return (3*h.count('+') - 2*h.count('-') - h.count('0'))/(len(h)+1)

    def remember(self, kind, url, origin, score=1):
        if not valid(kind,url) or not safe(origin):
            return
        key = hashlib.sha256((kind+'|'+url).encode()).hexdigest()[:24]
        self.data['liens'][key] = dict(module=kind, url=url, origine=origin,
                                       pertinence=min(10,max(1,int(score))), date=self.now.isoformat())

    def ranked_leads(self, kind, hours=72):
        rows = [r for r in self.data['liens'].values() if r.get('module') == kind
                and age(self.now,r.get('date')) < hours and valid(kind,r.get('url'))
                and type(r.get('pertinence')) is int and 1 <= r['pertinence'] <= 10]
        rows.sort(key=lambda r: (age(self.now,r['date'])//12, -r['pertinence'], -self.score(kind,r['url']),r['url']))
        ranked={}
        for row in rows:
            ranked.setdefault(row['url'],row['pertinence'])
            if len(ranked)==60:break
        return ranked

    def leads(self, kind, hours=72):
        return list(self.ranked_leads(kind,hours))


def provider_plan(memory, query, must, secondary):
    """Changer les termes après échec sans changer les critères de contrôle."""
    endpoints={'commons':'https://commons.wikimedia.org/', 'openverse':'https://api.openverse.org/',
               'loc':'https://www.loc.gov/'}
    available=[]
    for provider,url in sorted(endpoints.items(), key=lambda item:-memory.score('PHOTOS',item[1])):
        rec=memory.data['sources'].get('PHOTOS:'+urlparse(url).hostname,{})
        history=rec.get('historique')
        if isinstance(history,str) and history.endswith('----') and age(memory.now,rec.get('date'))<4:
            continue
        available.append((provider,url))
    issued=set()
    for provider,url in available:
        phrase=query
        if memory.score('PHOTOS',url)<0 and must and secondary:
            alternative=' '.join(dict.fromkeys((must[0],secondary[0])))
            if len(alternative.split())>=2:phrase=alternative
        issued.add((provider,phrase.casefold()))
        yield provider,url,phrase
    # Réaffecter une seule lecture à une variante ciblée, sans augmenter le budget.
    if len(available)<len(endpoints) and must and secondary:
        for provider,url in available:
            for term in secondary:
                phrase=' '.join(dict.fromkeys((must[0],term)))
                if len(phrase.split())>=2 and (provider,phrase.casefold()) not in issued:
                    yield provider,url,phrase
                    return
