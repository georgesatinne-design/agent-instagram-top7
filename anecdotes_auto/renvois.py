"""Utiliser les notes de bas de page comme annuaire, jamais comme preuves."""
from collections import Counter
import re
from urllib.parse import quote, urlparse
import requests
from bs4 import BeautifulSoup
from .catalogue import normalized,source_organization
from .politique_editoriale import accepte


def noms(seed):
    pattern=r'(?<= )[A-ZÀ-Ü][a-zà-ÿ]{3,}(?: (?:[A-Z]\. )?[A-ZÀ-Ü][a-zà-ÿ]{2,}){0,2}\b'
    counts=Counter()
    for f in seed:
        if not accepte(f):
            continue
        text=' '.join(f.get(k,'') for k in ('hook','fait','contexte','detail'))
        counts.update(set(re.findall(pattern,text)))
    return sorted((k for k,v in counts.items() if v>=2 and k not in ('Pour','Dans','Cette','Avec','Library','Journal')),
                  key=lambda k:(-counts[k],k))


def explorer(seed,offset,fetch):
    from .decouverte import documentary_link,documentary_url
    names=noms(seed)
    if not names:return [],0
    links={}
    size=min(4,len(names))
    for pos in range(offset,offset+size):
        label=names[pos%len(names)]
        lang=('en','fr')[pos//len(names)%2]
        index=f'https://{lang}.wikipedia.org/wiki/'+quote(label.replace(' ','_'))
        try:
            soup=BeautifulSoup(fetch(index),'html.parser')
        except (ValueError,requests.RequestException):
            continue
        for anchor in soup.select('li[id^=cite_note] a[href], .reference-text a[href]')[:200]:
            target=documentary_link(index,anchor['href'])
            if not documentary_url(target):continue
            path=normalized(urlparse(target).path.replace('-',' '))
            relevant=normalized(label) in path
            score=15 if relevant else 4
            links[target]=dict(url=target,priorite=score,titre=label,annuaire=index)
            if relevant:
                for old in seed:
                    url=old.get('url_source')
                    if not documentary_url(url) or source_organization(url)==source_organization(target):continue
                    if label in old.get('fait',''):
                        links[url]=dict(url=url,priorite=14,titre=label,annuaire=index)
    return sorted(links.values(),key=lambda x:-x['priorite'])[:24],(offset+size)%(2*len(names))
