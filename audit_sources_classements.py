"""Audit transversal des accès publics aux ventes, sans mutation ni classement produit."""
import datetime as dt
import re
import json
from pathlib import Path
from urllib.parse import urlparse
import requests
from bs4 import BeautifulSoup

# Une famille représente l'origine des données, pas le site qui les republie.
# Les sources candidates ne sont jamais des autorisations de publication.
SOURCES={
    'bdzoom':('https://www.bdzoom.com/meilleures-ventes/','NIQ','BD','HEBDOMADAIRE'),
    'livreshebdo':('https://www.livreshebdo.fr/meilleuresVentes','NIQ','BD_MANGA','HEBDOMADAIRE_GENERAL'),
    'edistat':('https://www.edistat.com/','EDISTAT','LIVRES','HEBDOMADAIRE_GENERAL'),
    'actualitte':('https://actualitte.com/thematique/70/meilleures-ventes','EDISTAT','LIVRES','HEBDOMADAIRE_GENERAL'),
    'bede':('https://www.bede.fr/meilleures-ventes','EDISTAT','BD_MANGA_COMICS','HEBDOMADAIRE_PARTIEL'),
    'mdcu':('https://www.mdcu.fr/news','BDFUGUE','COMICS','INDEX'),
    'bdfugue':('https://www.bdfugue.com/meilleures-ventes/comics','BDFUGUE','COMICS','30_JOURS_GLISSANTS'),
    'fnac_comics':('https://www.fnac.com/l36505/Meilleures-ventes-Comics/Comics/BD-et-Humour','FNAC','COMICS','PERIODE_A_VERIFIER'),
    'comicsblog':('https://www.comicsblog.fr/51553-Comics__le_classement_des_50_albums_sortis_en_2025_les_plus_vendus_en_France_hors_petit_prix','NIQ','COMICS','ANNUEL_2025_PARTIEL'),
    'mangactu':('https://mang-actu.com/classements-des-ventes/','ORIGINE_A_VERIFIER','MANGA','INDEX_TOP5'),
}
def probe(name, *, getter=requests.get):
    url,family,category,period=SOURCES[name]
    result={'source':name,'url':url,'famille':family,'categorie':category,'periode':period,
            'etat':'ACCES_NON_CONFIRME','autorise_publication':False}
    try:
        r=getter(url,timeout=(4,12),headers={'User-Agent':'Illyadera/1.0 audit des sources publiques'},allow_redirects=True)
        result['http']=r.status_code
        final=urlparse(r.url)
        expected=urlparse(url).hostname.removeprefix('www.')
        if (final.scheme!='https' or not final.hostname or final.hostname.removeprefix('www.')!=expected
            or final.username or final.password or final.port not in (None,443)):
            result['etat']='REDIRECTION_NON_AUTORISEE';return result
        r.raise_for_status()
        if len(r.content)>8_000_000:
            result['etat']='PAGE_TROP_VOLUMINEUSE';return result
        soup=BeautifulSoup(r.text,'html.parser')
        title=soup.title.get_text(' ',strip=True) if soup.title else ''
        body=soup.get_text(' ',strip=True)
        result['titre']=title[:160]
        if re.search(r'captcha|access denied|just a moment|verify you are human',title,re.I):
            result['etat']='ACCES_NON_CONFIRME';return result
        result['etat']='PAGE_LISIBLE'
        result['signal_ventes']=bool(re.search(r'meilleures\s+ventes|palmar[eè]s|classement\s+des\s+ventes',body,re.I))
        result['signal_30_jours']=bool(re.search(r'30\s+derniers?\s+jours',body,re.I))
    except (requests.RequestException,ValueError,AttributeError,TypeError) as exc:
        result['cause']=type(exc).__name__
    return result

def audit(*,getter=requests.get,now=None):
    rows=[probe(name,getter=getter) for name in SOURCES]
    families=sorted({r['famille'] for r in rows if r['etat']=='PAGE_LISIBLE' and r['signal_ventes'] and r['famille']!='ORIGINE_A_VERIFIER'})
    return {'date_utc':(now or dt.datetime.now(dt.timezone.utc)).isoformat(),'sources':rows,
            'familles_avec_signal_visible':families,'publication_autorisee':False,
            'limite':'Un signal textuel ne prouve ni un rang, ni une période, ni une couverture exhaustive.'}

if __name__=='__main__':
    target=Path('rapports_sources/audit_classements.json')
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(audit(),ensure_ascii=False,indent=2)+'\n',encoding='utf8')
