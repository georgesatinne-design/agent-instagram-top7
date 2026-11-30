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
    return host==root or host.endswith('.'+root) or host==origin
def open_credit_license(label,url,artist):
    label=str(label).strip()
    match=re.fullmatch(r'CC BY(?:-SA)? (?:2\.0|2\.5|3\.0|4\.0)',label,re.I)
    if not match or not artist:return False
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
