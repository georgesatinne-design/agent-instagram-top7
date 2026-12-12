"""Politique éditoriale des images : provenance, attribution, état des droits.
Une image publiée en ligne n'est pas nécessairement libre de droits.
Le mode éditorial demandé par le responsable accepte les images principales
des articles publics, sans prétendre qu'une licence a été accordée.
Aucun contournement d'accès, de filigrane ou de restriction explicite.
"""
import re
from urllib.parse import urlparse
def editorial_image_host(image_url,article_url):
    p=urlparse(image_url);s=urlparse(article_url)
    if p.scheme!='https' or p.username or p.password or p.port not in (None,443):return False
    host=p.hostname or '';origin=s.hostname or ''
    root=origin.removeprefix('www.')
    # CDN éditoriaux identifiés par le domaine de la source, pas de domaine arbitraire.
    cdns={'manga-news.com':{'www.manga-news.com','manga-news.com','img.manga-news.com','images.manga-news.com'},
          'comicsblog.fr':{'www.comicsblog.fr','comicsblog.fr','www.9emeart.fr','9emeart.fr'},
          'acbd.fr':{'www.acbd.fr','acbd.fr','i0.wp.com','i1.wp.com','i2.wp.com'}}
    if host in {'i0.wp.com','i1.wp.com','i2.wp.com'}:
        return p.path.startswith(('/www.'+root+'/','/'+root+'/'))
    return host==root or host.endswith('.'+root) or host==origin or host in cdns.get(root,set())
def open_credit_license(label,url,artist):
    label=str(label).strip()
    match=re.fullmatch(r'CC BY(?:-SA)? (?:2\.0|2\.5|3\.0|4\.0)',label,re.I)
    if not match or not isinstance(artist,str) or not artist.strip() or not isinstance(url,str):return False
    if re.fullmatch(r'(?:(?:unknown(?: author| photographer)?|auteur inconnu|photographe inconnu|inconnu|n/a)[ .,/;-]*)+',artist.strip(),re.I):
        return False
    family='by-sa' if '-sa' in label.lower() else 'by'
    return url.rstrip('/')=='https://creativecommons.org/licenses/'+family+'/'+label.split()[-1]
def credits_for(proofs):
    rows=[]
    for p in proofs:
        label=p.get('licence','')
        if not label.upper().startswith('CC BY'):continue
        row=' — '.join(str(x) for x in (p.get('auteur') or p.get('credit'),label,p.get('url_commons') or p.get('notice'),p.get('licence_url')) if x)
        if row not in rows:rows.append(row)
    return '\n\nVisuels recadrés :\n'+'\n'.join(rows) if rows else ''

def caption_free(record):
    """Ne pas masquer une attribution explicitement exigée.
    Droits non renseignés reste un statut inconnu, pas une autorisation."""
    label=str(record.get('licence','')).lower()
    if label=='droits non renseignés':
        # Exception éditoriale limitée au visuel principal de la source elle-même.
        # Un résultat de recherche ou une couverture trouvée ailleurs ne suffit pas.
        article=record.get('article')
        try:
            return bool(article and record.get('notice')==article
                        and record.get('origine')=='image principale'
                        and record.get('droits_verifies') is False and not record.get('licence_url')
                        and record.get('correspondance') and record.get('credit')
                        and urlparse(article).scheme=='https' and urlparse(article).hostname
                        and editorial_image_host(record.get('image_url',''),article))
        except (TypeError,ValueError,AttributeError):return False
    if record.get('droits_verifies') is False:return False
    return label in ('cc0 1.0','domaine public','public domain')
