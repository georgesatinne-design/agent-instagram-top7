"""V7 — découverte d'images REELLES liée au sens de chaque anecdote.

Sources: Commons (données de licence originales), Openverse (CC0/PDM + contrôle
supplémentaire de la page d'origine), Library of Congress (PD explicite seulement).
Pas de génération d'image, pas de photos choisies sur la seule popularité.

Un moteur automatique ne peut garantir des droits ou une pertinence parfaits: toute
preuve douteuse échoue fermée; le programme essaie ensuite une AUTRE anecdote.
"""
from __future__ import annotations

import preparation_privee as prive
import datetime as dt
import hashlib
import html
import io
import json
import os
import re
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

import requests
from PIL import Image, ImageOps

from .catalogue import STATE, read, write
from media_integrite import atomic_bytes, read_photo_cache
from .photos_reelles import (_fetch_file, _phash, PhotosIndisponibles, _valid_image_url)

COMMONS_API = 'https://commons.wikimedia.org/w/api.php'
OPENVERSE_API = 'https://api.openverse.org/v1/images/'
LOC_API = 'https://www.loc.gov/photos/'
UA = 'AgentAnecdotesBD/7.0 (recherche media en licence ouverte; GitHub Actions)'
CACHE = STATE / 'images_recherche_v7'
REQUETES_MAX_PAR_EXECUTION = 30
_requetes_faites = 0

def reinitialiser_quota(nombre=REQUETES_MAX_PAR_EXECUTION):
    global _requetes_faites, REQUETES_MAX_PAR_EXECUTION
    _requetes_faites=0
    REQUETES_MAX_PAR_EXECUTION=max(1,int(nombre))
MIN_DISTINCTES = 3
# Catégories très ciblées. Les images de contexte contemporain sont présentées comme
# telles; elles ne sont jamais légendées comme témoignages photographiques d'époque.
SCENES = {
 "hogarth-gravures-incendie": [[1,"L’ŒUVRE","William Hogarth A Harlot's Progress plate",["william hogarth"],["harlot"]],[3,"LA SUITE DU RÉCIT","William Hogarth A Harlot's Progress plate",["william hogarth"],["harlot"]],[4,"UNE AUTRE PLANCHE","William Hogarth A Harlot's Progress plate",["william hogarth"],["harlot"]]],
 "hogarth-heritage-huit-images": [[1,"L’ŒUVRE","William Hogarth A Rake's Progress plate",["william hogarth"],["rake"]],[3,"LA SUITE DU RÉCIT","William Hogarth A Rake's Progress plate",["william hogarth"],["rake"]],[4,"UNE AUTRE PLANCHE","William Hogarth A Rake's Progress plate",["william hogarth"],["rake"]]],

 "phoenix-oeuvre-inachevee": [[1,"LE CRÉATEUR","Osamu Tezuka portrait",["osamu tezuka","tezuka osamu"],["tezuka"]],[3,"LE MANGA - CONTEXTE","Phoenix Hi no Tori Osamu Tezuka exhibition",["phoenix","hi no tori"],["tezuka"]],[4,"LE LIEU - CONTEXTE","Osamu Tezuka manga museum Takarazuka",["tezuka"],["museum","takarazuka"]]],
 "mad-changement-format": [[1,"LE MAGAZINE","MAD magazine Harvey Kurtzman exhibition",["mad magazine"],["kurtzman","exhibition"]],[3,"LE CRÉATEUR","Harvey Kurtzman portrait",["harvey kurtzman"],["kurtzman"]],[4,"L’ÉDITEUR","William Gaines EC Comics portrait",["william gaines","bill gaines"],["gaines"]]],

 "blackjack-cinq-chapitres": [[1,"LE CRÉATEUR","Osamu Tezuka portrait",["osamu tezuka","tezuka osamu"],["tezuka"]],[3,"LE MANGA - CONTEXTE","Black Jack manga Osamu Tezuka exhibition",["black jack"],["tezuka","manga"]],[4,"LE CONTEXTE ÉDITORIAL","Osamu Tezuka manga museum exhibition",["osamu tezuka","tezuka osamu"],["museum","exhibition"]]],
 "superman-avant-action": [[1,"LE HÉROS","Superman statue sculpture",["superman"],["statue","sculpture"]],[3,"LE SCÉNARISTE","Jerry Siegel portrait",["jerry siegel"],["siegel"]],[4,"LE DESSINATEUR","Joe Shuster portrait",["joe shuster"],["shuster"]]],
 "spiderman-planches-anonymes": [[1,"LE HÉROS","Spider-Man sculpture exhibition",["spider-man","spiderman"],["statue","sculpture","exhibition"]],[3,"LE DESSINATEUR","Steve Ditko portrait",["steve ditko"],["ditko"]],[4,"LE LIEU DE CONSERVATION","Library of Congress Jefferson Building photograph",["library of congress"],["jefferson","building"]]],
 "wonderwoman-psychologue": [[1,"L’HÉROÏNE","Wonder Woman statue",["wonder woman"],["statue","sculpture"]],[3,"LE CRÉATEUR","William Moulton Marston portrait",["william moulton marston"],["marston"]],[4,"LE DESSINATEUR","Harry G Peter cartoonist",["harry g peter","harry george peter"],["peter","cartoonist"]]],
 "little-nemo-reves-journal": [[1,"LE RÊVE DESSINÉ","Little Nemo Winsor McCay comic strip",["little nemo"],["mccay"]],[3,"LE CRÉATEUR","Winsor McCay portrait",["winsor mccay"],["mccay"]],[4,"UNE AUTRE PLANCHE","Little Nemo Slumberland New York Herald comic",["little nemo"],["mccay","herald"]]],
 "asterix-cachets-pilote": [[1,"LE DESSINATEUR","Albert Uderzo portrait",["albert uderzo"],["uderzo"]],[3,"LE JOURNAL","Pilote magazine bande dessinée",["pilote"],["goscinny","magazine","journal"]],[4,"LE SCÉNARISTE","René Goscinny portrait",["rene goscinny"],["goscinny"]]],
 "peanuts-sept-journaux": [[1,"LE CRÉATEUR","Charles Schulz portrait",["charles schulz","charles m schulz"],["schulz"]],[3,"LA PRESSE - CONTEXTE","Peanuts Charles Schulz newspaper strip",["peanuts"],["schulz","newspaper"]],[4,"LE PERSONNAGE","Charlie Brown Peanuts statue",["charlie brown"],["peanuts","statue","sculpture"]]],
 "tintin-reportage-naissance": [[1,"LE REPORTER","Tintin Milou statue sculpture",["tintin"],["milou","statue","sculpture"]],[3,"LE CRÉATEUR","Hergé Georges Remi portrait",["herge","georges remi"],["herge","remi"]],[4,"LE JOURNAL","Le Petit Vingtième Tintin newspaper",["petit vingtieme"],["tintin","herge"]]],

 'peanuts-nom-refuse': [
  (1,'LE CRÉATEUR','Charles Schulz portrait',('charles schulz','charles m schulz'),('schulz',)),
  (3,'LA PRESSE - CONTEXTE','Peanuts Charles Schulz newspaper strip',('peanuts',),('schulz','newspaper')),
  (4,'LE PERSONNAGE','Charlie Brown Peanuts statue',('charlie brown',),('peanuts','statue','sculpture')),
 ],
 'mccay-pseudonyme-silas': [
  (1,'LE CRÉATEUR','Winsor McCay portrait',('winsor mccay',),('mccay',)),
  (3,'L’ŒUVRE','Dream of the Rarebit Fiend Winsor McCay',('rarebit fiend',),('mccay','silas')),
  (4,'UN AUTRE RÊVE DESSINÉ','Little Nemo Winsor McCay comic',('little nemo',),('mccay',)),
 ],
 'zigpuce-reprise-greg': [
  (1,'LES PERSONNAGES','Zig et Puce bande dessinée',('zig et puce','zig and puce'),('saint-ogan','greg')),
  (3,'LE CRÉATEUR ORIGINAL','Alain Saint Ogan portrait',('saint-ogan','saint ogan'),('alain',)),
  (4,'LE REPRENEUR','Michel Greg dessinateur portrait',('michel greg','michel regnier'),('greg','regnier')),
 ],
 'tezuka-premier-livre': [
  (1,'LE CRÉATEUR','Osamu Tezuka portrait',('osamu tezuka','tezuka osamu'),('tezuka',)),
  (3,'LE LIVRE','New Treasure Island Osamu Tezuka manga',('new treasure island','shin takarajima'),('tezuka','sakai')),
  (4,'LE CONTEXTE','Osamu Tezuka manga museum exhibition',('osamu tezuka','tezuka osamu'),('museum','exhibition')),
 ],
 'peanuts-woodstock-festival': [
  (1,'LE PERSONNAGE','Woodstock Peanuts bird sculpture',('woodstock',),('peanuts','snoopy')),
  (3,'LE FESTIVAL','Woodstock music festival 1969 photograph',('woodstock',),('1969','festival')),
  (4,'LE CRÉATEUR','Charles Schulz portrait',('charles schulz','charles m schulz'),('schulz',)),
 ],
 'franklin-lettres-glickman': [
  (1,'LE PERSONNAGE','Franklin Peanuts Charles Schulz',('franklin',),('peanuts','schulz')),
  (3,'LE CRÉATEUR','Charles Schulz portrait',('charles schulz','charles m schulz'),('schulz',)),
  (4,'LE PERSONNAGE CHARLIE BROWN','Charlie Brown Peanuts sculpture',('charlie brown',),('peanuts','sculpture')),
 ],
 'verbeek-bd-a-retourner': [
  (1,'LA PLANCHE RÉVERSIBLE','Gustave Verbeek Upside Downs comic',('verbeek','verbeck'),('upside','lovekins','muffaroo')),
  (3,'UN AUTRE EXEMPLE','The Upside Downs Gustave Verbeek newspaper 1904',('verbeek','verbeck'),('upside','lovekins','muffaroo')),
  (4,'UN DOCUMENT D ÉPOQUE','Gustave Verbeek upside downs 1903 1905',('verbeek','verbeck'),('upside','lovekins','muffaroo')),
 ],
 'saphir-theatre-takarazuka': [
  (1,'LE THÉÂTRE','Takarazuka Revue theatre Japan',('takarazuka',),('theatre','theater','revue')),
  (3,'LE CRÉATEUR','Osamu Tezuka portrait',('osamu tezuka','tezuka osamu'),('tezuka',)),
  (4,'LE CONTEXTE THÉÂTRAL','Takarazuka Revue historical performers',('takarazuka',),('revue','theatre','theater')),
 ],
 'krazykat-brique-amour': [
  (1,'LE PERSONNAGE - ARCHIVE','Krazy Kat George Herriman comic strip',('krazy kat',),('herriman','ignatz')),
  (3,'LE DUO - ARCHIVE','Krazy Kat Ignatz comic strip brick',('krazy kat',),('ignatz','brick')),
  (4,'LE POLICIER - ARCHIVE','Krazy Kat Officer Pupp George Herriman',('krazy kat',),('pupp','herriman')),
 ],
 'asterix-idefix-lecteurs': [
  (1, 'LE CREATEUR', 'René Goscinny portrait', ('rene goscinny',), ('goscinny',)),
  (3, 'LE JOURNAL', 'Pilote magazine bande dessinée', ('pilote',), ('goscinny','magazine','journal')),
  (4, 'LE DESSINATEUR', 'Albert Uderzo portrait', ('albert uderzo',), ('uderzo',)),
 ],
 'peanuts-spike-snoopy': [
  (1, 'LE CREATEUR', 'Charles Schulz portrait', ('charles schulz','charles m schulz'), ('schulz',)),
  (3, 'LE CHIEN SPIKE - ARCHIVE', 'Charles Schulz dog Spike', ('spike',), ('schulz',)),
  (4, 'LE PERSONNAGE', 'Snoopy Peanuts sculpture', ('snoopy',), ('peanuts',)),
 ],
 'peanuts-niche-incendie': [
  (1, 'LE CREATEUR', 'Charles Schulz portrait', ('charles schulz','charles m schulz'), ('schulz',)),
  (3, 'LE STUDIO - ARCHIVE', 'Charles Schulz studio 1966 fire', ('schulz',), ('fire','1966')),
  (4, 'LE PERSONNAGE', 'Snoopy doghouse Peanuts', ('snoopy',), ('doghouse','peanuts')),
 ],
 'astro-figurant-vedette': [
  (1, 'LE CREATEUR', 'Osamu Tezuka portrait', ('osamu tezuka','tezuka osamu'), ('tezuka',)),
  (3, 'LE PERSONNAGE', 'Astro Boy statue', ('astro boy','mighty atom','tetsuwan atom'), ('statue','sculpture')),
  (4, 'LE CONTEXTE ANIMATION', 'Mushi Production studio Astro Boy', ('mushi production',), ('astro boy','tezuka')),
 ],
 'tintin-chromos-savoirs': [
  (1, 'LE CREATEUR', 'Hergé Georges Remi portrait', ('herge','georges remi'), ('herge','remi')),
  (3, 'LES CHROMOS - DOCUMENT', 'Tintin chromos collection', ('tintin',), ('chromo','chromos')),
  (4, 'LE PERSONNAGE', 'Tintin monument statue', ('tintin',), ('statue','sculpture')),
 ],
 'yellowkid-guerre-journaux': [
  (1, 'LE PERSONNAGE - ARCHIVE', 'Yellow Kid Richard Outcault', ('yellow kid',), ('outcault','1896','1895')),
  (3, 'LA PRESSE - ARCHIVE', 'New York World Yellow Kid 1895', ('yellow kid',), ('world','1895')),
  (4, 'UN AUTRE DOCUMENT D EPOQUE', 'Yellow Kid New York Journal 1896', ('yellow kid',), ('journal','1896')),
 ],
 'bruxelles': [
  (1, 'LE LIEU', 'Magasins Waucquez', ('waucquez','comic strip center','comics art museum'), ('waucquez','bruxelles','brussels')),
  (3, 'LE CONTEXTE', 'Belgian Comic Strip Center', ('comic strip center','waucquez','centre belge'), ('bruxelles','brussels','waucquez')),
  (4, 'LE DETAIL', 'Waucquez Horta', ('waucquez','horta','comic strip center'), ('horta','waucquez','brussels')),
 ],
 'angouleme': [
  (1, 'LE LIEU AUJOURD HUI', 'Angoulême musée bande dessinée', ('angouleme','angoulême','cité bd'), ('bande dessinée','comic strip','cité bd','comics museum')),
  (3, 'LE CONTEXTE AUJOURD HUI', 'Angoulême cité BD', ('angouleme','angoulême','cité de la bd'), ('bande dessinée','comic strip','cité bd','comics museum')),
  (4, 'UN AUTRE REGARD', 'Angoulême musée', ('angouleme','angoulême','cité bd'), ('bande dessinée','comic strip','cité bd','comics museum')),
 ],
 'festival-scolaire-1975': [
  (1, 'CONCOURS DE 1975 - ARCHIVE', 'Concours scolaire Angoulême 1975', ('concours scolaire', 'concours de bande dessinee scolaire'), ('1975',)),
  (3, 'ARCHIVE DU CONCOURS', 'Concours scolaire 1975', ('concours scolaire',), ('1975',)),
  (4, 'DOCUMENT D EPOQUE', 'Angoulême scolaire BD 1975', ('concours scolaire',), ('1975',)),
 ],
 'festival': [
  (1, 'LE FESTIVAL AUJOURD HUI', 'Festival Angoulême BD', ('angouleme','angoulême','festival'), ('festival','bande dessinée','comic strip')),
  (3, 'LE CONTEXTE AUJOURD HUI', 'Festival Angoulême exposition', ('angouleme','angoulême','festival'), ('festival','bande dessinée','comic strip')),
  (4, 'LE LIEU AUJOURD HUI', 'Festival Angoulême public', ('angouleme','angoulême','festival'), ('festival','bande dessinée','comic strip')),
 ],
 'topffer': [
  (1, 'LE PIONNIER', 'Rodolphe Töpffer portrait', ('Rodolphe Töpffer','Rodolphe Topffer','Rodolphe Toepffer'), ('töpffer','topffer','toepffer')),
  (3, 'SON OEUVRE', 'Rodolphe Töpffer estampes', ('Rodolphe Töpffer','Rodolphe Topffer','Rodolphe Toepffer'), ('töpffer','topffer','toepffer')),
  (4, 'UN DOCUMENT D EPOQUE', 'Rodolphe Töpffer Vieux Bois', ('Rodolphe Töpffer','Rodolphe Topffer','Rodolphe Toepffer'), ('töpffer','topffer','toepffer')),
 ],
 'lucky': [
  (1, 'LE CREATEUR', 'Morris Maurice de Bevere', ('Maurice de Bevere','Lucky Luke Morris','Morris y Goscinny'), ('morris','de bevere','lucky luke')),
  (3, 'LA COLLABORATION', 'Goscinny Morris', ('goscinny',), ('morris',)),
  (4, 'UNE AUTRE IMAGE', 'René Goscinny portrait', ('goscinny',), ('rene','rené','portrait','scenarist')),
 ],
 'spirou': [
  (1, 'LE JOURNAL', 'Journal Spirou', ('spirou','dupuis'), ('spirou','dupuis')),
  (3, 'LES ORIGINES', 'Spirou Charleroi', ('spirou','charleroi'), ('spirou','charleroi')),
  (4, 'LE CONTEXTE', 'Dupuis Charleroi', ('dupuis','spirou','charleroi'), ('dupuis','charleroi')),
 ],
}

# Curated facts may have an independently written scenario. For facts not present,
# we use ONLY the group-level scene vocabulary above, never a random stock-photo query.
BLOCKED_KEYS = ('ai-generated','ai generated','ai-assisted','ai assisted','generative ai',
                'artificial intelligence generated','generated by ai','created with ai',
                'midjourney','stable diffusion','dall-e','nightcafe','ideogram',
                'text-to-image','text to image','synthetic image')
FILE_EXT = re.compile(r'\.(jpe?g|png|webp)$', re.I)


def norm(text):
    s=unicodedata.normalize('NFKD',str(text or '').lower())
    return ''.join(c for c in s if not unicodedata.combining(c))


def clean(text):
    return html.unescape(re.sub('<[^>]+>',' ',str(text or ''))).strip()


def _anchor_match(blob,aliases):
    normal=norm(blob)
    return any(norm(a) in normal for a in aliases if len(a)>3)


def _field(meta,key):
    raw=(meta or {}).get(key) or {}
    return clean(raw.get('value','') if isinstance(raw,dict) else raw)


def _commons_results(query,session,*,limit=18):
    params={'action':'query','format':'json','formatversion':'2','generator':'search',
            'gsrsearch':query,'gsrnamespace':6,'gsrlimit':limit,
            'prop':'imageinfo','iiprop':'mime|size|extmetadata|url','iiurlwidth':1400}
    r=session.get(COMMONS_API,params=params,headers={'User-Agent':UA},timeout=18)
    r.raise_for_status()
    pages=(r.json().get('query') or {}).get('pages') or []
    results=[]
    for p in pages:
        title=str(p.get('title',''))
        info=(p.get('imageinfo') or [{}])[0]
        meta=info.get('extmetadata') or {}
        if not title.startswith('File:') or not FILE_EXT.search(title):continue
        if info.get('mime') not in ('image/jpeg','image/png','image/webp'):continue
        desc=_field(meta,'ImageDescription')
        lic=norm(_field(meta,'LicenseShortName')+' '+_field(meta,'UsageTerms'))
        from image_policy import open_credit_license
        if prive.active():pass
        elif 'cc by' in lic or 'cc-by' in lic:
            if not open_credit_license(_field(meta,'LicenseShortName'),_field(meta,'LicenseUrl'),_field(meta,'Artist')):continue
        elif not any(tag in lic for tag in ('cc0','cc-zero','public domain','domaine public')):continue
        results.append({'provider':'commons','title':title[5:],'description':desc,
                        'meta_text':title+' '+desc,'license_label':lic.strip(),'creator':_field(meta,'Artist'),
                        'url':info.get('thumburl') or info.get('url'),
                        'page_url':'https://commons.wikimedia.org/wiki/'+title.replace(' ','_')})
    return results


def _openverse_results(query,session,*,limit=20):
    # Une recherche de secours, JAMAIS preuve unique d'une licence.
    r=session.get(OPENVERSE_API,params={'q':query,'page_size':limit,**({} if prive.active() else {'license':'cc0,pdm'})},
                  headers={'User-Agent':UA},timeout=16)
    r.raise_for_status()
    out=[]
    for obj in (r.json().get('results') or []):
        lic=str(obj.get('license','')).lower()
        if (not prive.active() and lic not in ('cc0','pdm')) or obj.get('mature'):continue
        url=str(obj.get('url') or '');landing=str(obj.get('foreign_landing_url') or '')
        if not url.startswith('https://') or not landing.startswith('https://'):continue
        # Recherche transversale; la source d'origine doit rester vérifiable.
        out.append({'provider':'openverse','title':str(obj.get('title') or ''),
            'description':' '.join(str(t.get('name') or '') for t in obj.get('tags') or [] if isinstance(t,dict)),
            'meta_text':str(obj.get('title') or '')+' '+' '.join(str(t.get('name') or '') for t in obj.get('tags') or [] if isinstance(t,dict)),
            'url':url,'page_url':landing,'license_label':lic.strip(),
            'license_url':str(obj.get('license_url') or ''),'creator':str(obj.get('creator') or ''),
            'source':str(obj.get('provider') or ''),'id':str(obj.get('id') or '')})
    return out


def _loc_results(query,session,*,limit=20):
    r=session.get(LOC_API,params={'fo':'json','q':query,'c':limit},
                  headers={'User-Agent':UA},timeout=16)
    r.raise_for_status()
    out=[]
    for item in (r.json().get('results') or []):
        rights=' '.join(str(item.get(k) or '') for k in ('rights','rights_and_access','rights_advisory'))
        # "No known restrictions" alone is NOT proof of public-domain status.
        if not prive.active() and ('public domain' not in norm(rights) or 'restricted' in norm(rights)):continue
        imgs=item.get('image_url') or []
        img=imgs[-1] if isinstance(imgs,list) and imgs else imgs if isinstance(imgs,str) else ''
        if not img or not str(img).startswith('https://'):continue
        out.append({'provider':'loc','title':str(item.get('title') or ''),
          'description':' '.join(item.get('subject') or []) if isinstance(item.get('subject'),list) else str(item.get('description') or ''),
          'meta_text':str(item.get('title') or '')+' '+str(item.get('subject') or ''),
          'url':img,'page_url':str(item.get('id') or ''),'license_label':(rights.strip() or prive.INCONNU) if prive.active() else 'public domain explicit','license_url':'',
          'creator':'Library of Congress'})
    return out


def _safe_image_url(url,provider):
    try:
        p=urlparse(url)
        if p.scheme!='https' or p.username or p.password or p.port not in (None,443):return False
        host=p.hostname or ''
        if provider=='commons':return _valid_image_url(url)
        if provider=='openverse':
            return host in {'live.staticflickr.com','farm.staticflickr.com','cdn.stocksnap.io','images.pexels.com','upload.wikimedia.org','thumb.wikimedia.org'}
        if provider=='loc':return host in {'www.loc.gov','loc.gov','cdn.loc.gov','tile.loc.gov','tile.loc.gov'}
        return False
    except (ValueError,TypeError):return False


def _verify_external_license(item,session):
    if item['provider']=='loc':
        return item['license_label']=='public domain explicit' and item['page_url'].startswith('https://www.loc.gov/')
    if item['provider']!='openverse':return False
    lic=item['license_label'];landing=item['page_url']
    host=urlparse(landing).hostname or ''
    # Wikimedia hosted assets are always re-resolved via the Commons original API.
    if host=='commons.wikimedia.org':return False
    if lic!='cc0':return False
    if not item.get('license_url','').startswith('https://creativecommons.org/publicdomain/zero/'):
        return False
    if host not in {'www.flickr.com','flickr.com','stocksnap.io','www.stocksnap.io','www.pexels.com','pexels.com'}:
        return False
    # Independent origin-page check. Failure means no use; Openverse alone is not proof.
    try:
        r=session.get(landing,headers={'User-Agent':UA},timeout=13,allow_redirects=False)
        r.raise_for_status()
        if urlparse(r.url).hostname != host or len(r.content)>1_500_000:return False
        body=norm(r.text)
        return bool('cc0' in body or 'cc zero' in body or 'creative commons zero' in body or 'public domain dedication' in body)
    except requests.RequestException:return False


def _download_external(item,session):
    url=item['url'];provider=item['provider']
    if not _safe_image_url(url,provider):raise PhotosIndisponibles('Origine image hors liste autorisée')
    if prive.active():
        notice=urlparse(item['page_url'])
        hosts={'loc':{'www.loc.gov','loc.gov'},'openverse':{'www.flickr.com','flickr.com','stocksnap.io','www.stocksnap.io','www.pexels.com','pexels.com'}}
        if notice.scheme!='https' or notice.hostname not in hosts.get(provider,set()) or notice.username or notice.password or notice.port not in (443,None):
            raise PhotosIndisponibles('Notice hors liste autorisée')
    elif not _verify_external_license(item,session):raise PhotosIndisponibles('Licence à la source non confirmée')
    r=session.get(url,timeout=23,stream=True,headers={'User-Agent':UA},allow_redirects=False)
    try:
        r.raise_for_status()
        if not _safe_image_url(r.url,provider):raise PhotosIndisponibles('Redirection interdite')
        if not str(r.headers.get('Content-Type','')).startswith('image/'):
            raise PhotosIndisponibles('Média non image')
        size=0;chunks=[]
        for part in r.iter_content(65536):
            size+=len(part)
            if size>10_000_000:raise PhotosIndisponibles('Média trop lourd')
            chunks.append(part)
        data=b''.join(chunks)
    finally:r.close()
    with Image.open(io.BytesIO(data)) as raw:
        if min(raw.size)<420 or raw.width*raw.height>55_000_000:
            raise PhotosIndisponibles('Définition image incompatible')
        img=ImageOps.exif_transpose(raw).convert('RGB')
        img.thumbnail((1800,1800),Image.Resampling.LANCZOS)
        out=io.BytesIO();img.save(out,'JPEG',quality=89,optimize=True)
    label=(item.get('license_label') or prive.INCONNU) if prive.active() else ('CC0 1.0' if provider=='openverse' else 'Public domain explicit')
    original=prive.conserver(data,url,notice=item['page_url'],titre=item['title'],licence=label,licence_url=item.get('license_url'),auteur=item.get('creator'))
    return out.getvalue(),{**({'original_sha256':original,'preparation_privee':True,'licence_url':item.get('license_url')} if original else {}),
      'titre_commons':item['title'],'url_commons':item['page_url'],'image_url':url,
      'licence':label,
      'auteur':item.get('creator',''),'description':item.get('description','')[:400],
      'date_collecte':dt.datetime.now(dt.timezone.utc).isoformat(),'illustration_IA':False,
      'provider':provider}


def _file_from_candidate(item,session,cache):
    if item['provider']=='commons':
        title=item['title']
        key=hashlib.sha256(('commons:'+title).encode()).hexdigest()[:24]
        file=cache/(key+'.jpg');proof_file=cache/(key+'.json')
        meta=read_photo_cache(file,proof_file,expected_title=title)
        if meta is not None:return file,meta
        # This checks Commons metadata afresh before first download.
        # Les reproductions d'oeuvres de Rodolphe Töpffer sont aussi
        # éligibles lorsqu'il EST identifié comme artiste sur la notice Commons.
        artist=norm(item.get('creator',''))
        old_work=('topffer' in artist) and ('public domain' in item.get('license_label',''))
        blob,meta=_fetch_file(session,title,{'domaine_public_ancien':old_work,
                                             'artiste_mort_avant_1900':old_work})
    else:
        key=hashlib.sha256((item['provider']+':'+item['page_url']).encode()).hexdigest()[:24]
        file=cache/(key+'.jpg');proof_file=cache/(key+'.json')
        meta=read_photo_cache(file,proof_file,expected_notice=item['page_url'])
        if meta is not None:return file,meta
        blob,meta=_download_external(item,session)
    meta['sha256']=hashlib.sha256(blob).hexdigest()
    atomic_bytes(file,blob);write(proof_file,meta)
    return file,meta


def _match_candidate(candidate,scene):
    page,role,query,must,secondary=scene
    blob=clean(candidate['meta_text'])
    if any(bad in norm(blob) for bad in BLOCKED_KEYS):return False
    if 'peanuts' in norm(query) and re.search(
            r'\b(?:trail mix|cranberries|peanut butter|salted peanuts|roasted peanuts|arachides|cacahuetes)\b',norm(blob)):
        return False
    if not _anchor_match(blob,must):return False
    # Preserve relevance; query-ranked results cannot stand in for exact metadata.
    if not _anchor_match(blob,secondary):return False
    # For group-specific contextual shots, no photograph is labelled archival
    # without date provenance. Role names explicitly say "AUJOURD HUI".
    return True


def _cached_search(provider,query,session,cache):
    key=hashlib.sha256((('prive|' if prive.active() else '')+provider+'|'+query).encode()).hexdigest()[:24]
    path=cache/'recherches'/(key+'.json')
    try:
        saved=read(path,{}) or {}
        results=saved.get('results')
        if isinstance(results,list) and all(isinstance(x,dict) and x.get('provider')==provider and x.get('title') and isinstance(x.get('meta_text'),str) for x in results):
            age=dt.datetime.now(dt.timezone.utc)-dt.datetime.fromisoformat(saved['when'])
            if 0<=age.total_seconds()<(7 if results else 1)*24*3600:return results
    except (ValueError,KeyError,TypeError,AttributeError,OSError):pass
    global _requetes_faites
    if _requetes_faites>=REQUETES_MAX_PAR_EXECUTION:
        raise PhotosIndisponibles('Budget de recherches atteint; continuer au prochain lancement')
    _requetes_faites+=1
    if provider=='commons':out=_commons_results(query,session)
    elif provider=='openverse':out=_openverse_results(query,session)
    else:out=_loc_results(query,session)
    write(path,{'when':dt.datetime.now(dt.timezone.utc).isoformat(),'results':out})
    return out


def discover(fact,*,session=None,cache=None,existing_proofs=(),min_required=3,budget=12,memory=None):
    """A new image is never added merely to fill space.

    Queries search the described real subject, record page-specific relevance,
    validate external rights and reject perceptual duplicates before selection.
    """
    session=session or requests.Session();cache=Path(cache or CACHE)
    cache.mkdir(parents=True,exist_ok=True)
    prefix=fact['id'].split('-')[0]
    scenes=SCENES.get(fact['id']) or SCENES.get(prefix)
    if not scenes:
        from .decouverte_structuree import scenes_for
        scenes=scenes_for(fact)
    if not scenes:raise PhotosIndisponibles('Sujet sans plan de recherche photographique précis: '+prefix)
    from autonomie.memoire import Memory,provider_plan
    memory=memory or Memory()
    selected=[];proofs=[];hashes=[];origins=set();logs=[]
    # Une scène trouvée ne doit pas être recherchée de nouveau à chaque échec
    # de la suivante. Lier le checkpoint au fait et au scénario exacts.
    from .catalogue import fingerprint as fact_fingerprint
    progress=None
    if prive.active():
        key=hashlib.sha256(json.dumps([fact['id'],fact_fingerprint(fact),scenes],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        progress=cache/'progression'/(key+'.json')
    saved=read(progress,{}) if progress is not None else {}
    if not isinstance(saved,dict):saved={}
    attempts=saved.get('essais',{})
    if not isinstance(attempts,dict):attempts={}
    def checkpoint():
        if progress is not None:
            write(progress,dict(essais=attempts,scenes=[{'fichier':p.name,'preuve':r}
                          for p,r in zip(selected,proofs)]))
    by_page={row[0]:row for row in scenes}
    for row in saved.get('scenes',[]) if isinstance(saved.get('scenes'),list) else []:
        try:
            proof=row['preuve'];name=row['fichier'];page=proof['page']
            if (page not in by_page or page in {p['page'] for p in proofs}
                    or Path(name).name!=name or proof.get('fact_id')!=fact['id']
                    or proof.get('role')!=by_page[page][1] or not name.endswith('.jpg')
                    or not proof.get('pertinence')):continue
            image=cache/name
            meta=read_photo_cache(image,image.with_suffix('.json'),expected_notice=proof['url_commons'])
            if not meta or any(meta.get(k)!=proof.get(k) for k in ('sha256','licence','licence_url','auteur','image_url','original_sha256')):continue
            origin=proof['url_commons'];phash=_phash(image)
            if origin in origins or any((phash^h).bit_count()<=6 for h in hashes):continue
            selected.append(image);proofs.append(proof);hashes.append(phash);origins.add(origin)
        except (KeyError,TypeError,ValueError,OSError):continue
    for page,role,query,must,secondary in scenes:
        if page in {p['page'] for p in proofs}:continue
        ok=False
        # Réserver des recherches aux autres scènes, et changer de point
        # d'entrée après une tentative incomplète.
        routes=list(provider_plan(memory,query,must,secondary))
        if prive.active() and routes:
            attempt=attempts.get(str(page),0)
            if type(attempt) is not int or attempt<0:attempt=0
            offset=(attempt*3)%len(routes)
            routes=(routes[offset:]+routes[:offset])[:3]
            attempts[str(page)]=attempt+1
            checkpoint()
        for provider,endpoint,phrase in routes:
            if budget<=0:break
            budget-=1
            try:results=_cached_search(provider,phrase,session,cache)
            except (requests.RequestException,ValueError,KeyError) as exc:
                memory.observe('PHOTOS',endpoint,'-')
                logs.append(f'{provider} p{page}: {type(exc).__name__}');continue
            # Favor title, specific place and enough detail (without search-engine inventing proof).
            candidates=[x for x in results if _match_candidate(x,(page,role,query,must,secondary))]
            candidates.sort(key=lambda x: (int(_anchor_match(x['title'],must)),
                                           int(x['provider']=='commons')),reverse=True)
            for cand in candidates[:8]:
                try:
                    image_path,meta=_file_from_candidate(cand,session,cache)
                    origin=meta.get('url_commons') or cand.get('page_url')
                    fingerprint=_phash(image_path)
                    if origin in origins or any((fingerprint^h).bit_count()<=6 for h in hashes):
                        continue
                    proof={**meta,'page':page,'role':role,
                       'pertinence':f'Photographie retrouvée sur le sujet « {query} » ; relation confirmée dans son titre/description.',
                       'epoque':'contemporaine' if 'AUJOURD HUI' in role else 'non attestée',
                       'famille_source':origin,'fact_id':fact['id'],'intention_editoriale':fact.get('hook','')}
                    selected.append(image_path);proofs.append(proof);hashes.append(fingerprint)
                    origins.add(origin);ok=True;checkpoint();break
                except (PhotosIndisponibles,requests.RequestException,OSError,ValueError,KeyError) as exc:
                    logs.append(f'{provider} p{page}: {type(exc).__name__} {str(exc)[:65]}')
            memory.observe('PHOTOS',endpoint,'+' if ok else '0')
            if ok:break
        # Le repli Web général ne complète en atelier qu'une dernière scène.
        if not ok and budget>0 and (not prive.active() or len(selected)>=min_required-1):
            if prive.active():
                global _requetes_faites
                if _requetes_faites>=REQUETES_MAX_PAR_EXECUTION:
                    raise PhotosIndisponibles('Budget de recherches atteint')
                _requetes_faites+=1
            budget-=1
            from illyadera_image_search import anecdote_web_candidates
            from actus_9e_art.illustrations import download
            from actus_9e_art.web_images import public_url
            for record in anecdote_web_candidates(fact,(page,role,query,must,secondary),session):
                if not public_url(record['image_url']):continue
                try:
                    dest=cache/(hashlib.sha256(record['image_url'].encode()).hexdigest()[:24]+'.jpg')
                    download(session,record,dest)
                    fingerprint=_phash(dest);origin=record['notice']
                    if origin in origins or any((fingerprint^h).bit_count()<=6 for h in hashes):continue
                    proof={**record,'titre_commons':record['titre'],'url_commons':origin,'auteur':record['credit'],
                           'page':page,'role':role,'pertinence':'Deux ancres narratives confirmées sur la page source',
                           'epoque':'non attestée','famille_source':origin,'fact_id':fact['id'],'illustration_IA':False}
                    write(dest.with_suffix('.json'),proof)
                    selected.append(dest);proofs.append(proof);hashes.append(fingerprint);origins.add(origin);ok=True;checkpoint();break
                except (requests.RequestException,OSError,ValueError,KeyError):continue
        if not ok:
            logs.append(f'p{page}: image pertinente introuvable')
            if page==1 and not prive.active():break
    checkpoint()
    if len(selected)<min_required or 1 not in [p['page'] for p in proofs]:
        raise PhotosIndisponibles(f'Photothèque multi-sources insuffisante pour {fact["id"]}: '
           f'{len(selected)}/{min_required} photographies distinctes ; '+ ' | '.join(logs)[:420])
    ordered=sorted(zip(selected,proofs),key=lambda pair:pair[1]['page'])
    return [p for p,_ in ordered],[r for _,r in ordered]


def resolve_avance(fact,*,session=None,cache=None,memory=None):
    """Conserve les scènes vérifiées puis active une recherche multi-sources.

    If a curated scenario is incomplete, the system does not publish it; an
    independently verified alternative is searched and audited separately.
    """
    if session is None:
        with requests.Session() as shared:
            return resolve_avance(fact,session=shared,cache=cache,memory=memory)
    from .archives_institutionnelles import FACTS,galerie,resolve as resolve_institution
    archive_issue=''
    if fact['id'] in FACTS or galerie(fact) or (prive.active() and (fact.get('preuve_structuree') or {}).get('propriete') in ('BAPTEME','RETOUR_ECOLE')):
        try:return resolve_institution(fact,session=session)
        except PhotosIndisponibles as exc:
            archive_issue=str(exc)[:350]
            print('ARCHIVES_INSTITUTIONNELLES',archive_issue,flush=True)
    from .photos_reelles import resolve as resolve_curated
    old_problem=''
    try:
        return resolve_curated(fact,session=session,cache=cache)
    except PhotosIndisponibles as exc:
        old_problem=str(exc)
    try:
        return discover(fact,session=session,cache=cache,memory=memory)
    except PhotosIndisponibles as exc:
        raise PhotosIndisponibles((archive_issue+' ; ' if archive_issue else '')+'Scènes approuvées: '+old_problem[:180]+' ; recherche 3 sources: '+str(exc)[:450]) from exc
