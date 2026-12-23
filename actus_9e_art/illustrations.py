"""Recherche iconographique ACTUS : notices Commons, licences et correspondance du sujet.
Conservation de la provenance pour décision du propriétaire en atelier privé.
"""
import preparation_privee as prive
import hashlib,io,re,time
from pathlib import Path
from urllib.parse import urlparse,urljoin,unquote
import requests
from PIL import Image,ImageOps
from .collecte import fold,fetch,allowed
from bs4 import BeautifulSoup
from .page_images import discover,license_name
from anecdotes_auto.photos_reelles import BAD_SIGNS,_meta_value,_valid_image_url
API='https://commons.wikimedia.org/w/api.php'
STOP=set('janvier fevrier mars avril mai juin juillet aout septembre octobre novembre decembre lundi mardi mercredi jeudi vendredi samedi dimanche premier 1er 2eme 2026 2027 avec dans pour cette cette des les une sur par prix manga comics bande dessinee actualite nouveau nouvelle apres entre museum musee exposition edition publication termine'.split())

def tokens(s):
    return set(re.findall(r'[a-z0-9]{3,}',fold(s)))-STOP

def specific(q):
    return len(tokens(q))>=2 and not re.search(r'\d',q) and not re.fullmatch(r'(?:[A-Z]{2,} )?[A-Z]{2,}',q)

def queries(item):
    anchors=[a for a in item.get('anchors',[]) if len(tokens(a))>=2]
    # Expressions propres et titres d'œuvre, jamais la rubrique seule.
    names=re.findall(r'[A-ZÀ-ÖØ-Þ][\w’\'-]+(?: (?:[A-ZÀ-ÖØ-Þ][\w’\'-]+|de|du|et|la|le)){1,5}',item['title'])
    quoted=re.findall(r'[«“"]([^»”"]{4,75})[»”"]',item['title'])
    # Les noms propres présents dans le corps sont admissibles comme contexte
    # seulement si la notice confirme ces mêmes noms.
    context=re.findall(r'[A-ZÀ-ÖØ-Þ][\w’\'-]+(?: (?:[A-ZÀ-ÖØ-Þ][\w’\'-]+|de|du|et|la|le)){1,4}',item.get('body',''))
    places=re.findall(r'(?:forêt|festival|salon|musée) (?:de |d[’\']|du )?[A-ZÀ-ÖØ-Þ][\w’\'-]+',item.get('body',''))
    # Noms d’œuvres et créateurs indépendamment de la casse des titres de presse.
    subject=item['title']+' '+item.get('body','')
    extra=[]
    for pattern in (r'(?i:\b(?:manga|roman graphique|serie|série|comics|festival)) (?:de |du |d[’\x27])?([A-ZÀ-ÖØ-Þ][\w’-]+(?: [A-ZÀ-ÖØ-Þ][\w’-]+){0,3})',):
        extra.extend(m.group(1) for m in re.finditer(pattern,subject))
    return list(dict.fromkeys(q for q in anchors+quoted+names+context+places+extra if specific(q)))[:14]

def candidate(page,query,item,*,strict=False):
    info=(page.get('imageinfo') or [{}])[0];meta=info.get('extmetadata') or {}
    title=page.get('title','')
    description=_meta_value(meta,'ImageDescription')
    artist=_meta_value(meta,'Artist')
    license=_meta_value(meta,'LicenseShortName')
    license_url=_meta_value(meta,'LicenseUrl')
    text=' '.join((title,description,artist,_meta_value(meta,'Categories')))
    if BAD_SIGNS.search(text) or re.search(r'\b(?:ai art|generative ai|synthetic media)\b',text,re.I):return None
    if re.search(r'logo|icon|placeholder|banner|flag|map|cosplay|fan art|wax|tussaud|school|signature|parade|training.day|metal.fest|concert',title,re.I):return None
    if (strict or not prive.active()) and not re.fullmatch(r'CC BY (?:2\.5|[234]\.0)|CC BY-SA 4\.0|CC0 1\.0',license,re.I):return None
    if strict or not prive.active():
        expected='https://creativecommons.org/publicdomain/zero/1.0/' if license.lower().startswith('cc0') else 'https://creativecommons.org/licenses/'+('by-sa' if 'BY-SA' in license.upper() else 'by')+'/'+license.split()[-1]+'/'
        if license_url.rstrip('/')!=expected.rstrip('/') or not artist or len(artist)>200:return None
    # Une expression spécifique complète doit être présente dans la notice.
    if not specific(query) or not tokens(query)<=tokens(title+' '+description):return None
    if re.search(r'\b(crossover|cross.over)\b',fold(item['title'])) and not {'marvel','star','wars'}<=tokens(title+' '+description):return None
    if not tokens(query)<=tokens(item['title']+' '+item.get('body','')+' '+' '.join(item.get('anchors',[]))):return None
    url=(info.get('url') if prive.active() else None) or info.get('thumburl') or info.get('url')
    if not _valid_image_url(url):return None
    notice=info.get('descriptionurl','')
    p=urlparse(notice)
    if p.scheme!='https' or p.hostname!='commons.wikimedia.org' or not p.path.startswith('/wiki/File:'):return None
    return {'article':item['url'],'notice':notice,'image_url':url,'credit':artist[:200],
            'licence':license or prive.INCONNU,'licence_url':license_url,'correspondance':query,'titre':title}

def download(session,record,path):
    with session.get(record['image_url'],timeout=(4,15),stream=True,allow_redirects=False) as r:
        r.raise_for_status()
        if r.status_code!=200:raise ValueError('Redirection image')
        data=bytearray()
        for block in r.iter_content(65536):
            data.extend(block)
            if len(data)>8_000_000:raise ValueError('Image trop grande')
    with Image.open(io.BytesIO(data)) as src:
        if min(src.size)<140 or src.width*src.height<30000 or src.width*src.height>30_000_000:raise ValueError('Dimensions image')
        image=ImageOps.exif_transpose(src).convert('RGB')
        image.thumbnail((1600,1600))
        if min(image.size)<340:
            factor=340/min(image.size)
            image=image.resize(tuple(round(v*factor) for v in image.size),Image.Resampling.LANCZOS)
        image.save(path,'JPEG',quality=92)
    if prive.active():
        record['original_sha256']=prive.conserver(data,record['image_url'],**{k:v for k,v in record.items() if k!='url'})
        record.update(preparation_privee=True,diffusion=False)
    record['sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
    return record

def official_candidates(html,item,*,strict=False):
    """Uniquement une licence explicite attachée au visuel, jamais le copyright du site."""
    soup=BeautifulSoup(html,'html.parser')
    for figure in soup.select('article figure, main figure'):
        img=figure.find('img')
        if not img:continue
        caption=figure.find('figcaption')
        description=' '.join((img.get('alt',''),caption.get_text(' ',strip=True) if caption else ''))
        if BAD_SIGNS.search(description):continue
        match=next((q for q in queries(item) if specific(q) and tokens(q)<=tokens(description)),None)
        if not match:continue
        link=figure.select_one('a[rel~="license"]')
        credit=figure.select_one('[itemprop="creator"], [itemprop="creditText"]')
        if prive.active() and not strict:
            url=urljoin(item['url'],img.get('src',''))
            p=urlparse(url)
            if (not img.get('src') or p.scheme!='https' or p.hostname!=urlparse(item['url']).hostname
                    or p.username or p.password or p.port not in (None,443)):continue
            label=link.get('href','') if link else ''
            yield {'article':item['url'],'notice':item['url'],'image_url':url,
                   'credit':credit.get_text(' ',strip=True)[:200] if credit else '',
                   'licence':license_name(label) or prive.INCONNU,'licence_url':label,
                   'correspondance':match,'titre':description[:180],'droits_verifies':False}
            continue
        if not link or not credit:continue
        licence_url=link.get('href','')
        m=re.fullmatch(r'https://creativecommons.org/(licenses/(by|by-sa)/(2\.5|[234]\.0)|publicdomain/zero/1\.0)/?',licence_url)
        if not m:continue
        if m[2]=='by-sa' and m[3]!='4.0':continue
        artist=credit.get_text(' ',strip=True)
        if not artist or len(artist)>200 or BAD_SIGNS.search(artist):continue
        url=urljoin(item['url'],img.get('src',''))
        p=urlparse(url)
        if p.scheme!='https' or p.hostname!=urlparse(item['url']).hostname or p.username or p.password or p.port not in (None,443):continue
        yield {'article':item['url'],'notice':item['url'],'image_url':url,'credit':artist,
               'licence':('CC BY-SA ' if m[2]=='by-sa' else 'CC BY ')+m[3] if m[2] else 'CC0 1.0','licence_url':licence_url,
               'correspondance':match,'titre':description[:180]}

def source_candidates(html,item):
    from image_policy import editorial_image_host
    rows=discover(html,item['url'])
    ranked=[]
    for row in rows:
        if not editorial_image_host(row['image_url'],item['url']): 
            print('ACTUS_IMAGE_HOST_REFUSE',urlparse(row['image_url']).hostname)
            continue
        evidence=row['description']+' '+unquote(urlparse(row['image_url']).path).replace('_',' ').replace('-',' ')
        if BAD_SIGNS.search(evidence+' '+row['credit']):continue
        licence=license_name(row['licence_url'])
        match=next((q for q in list(dict.fromkeys(item.get('image_anchors',[])+queries(item))) if len(tokens(q))>=2 and tokens(q)<=tokens(evidence)),None)
        main=row['origine']=='image principale'
        if not match and not main:continue
        if not prive.active() and row['licence_url'] and not licence:continue
        if not prive.active() and licence and not row['credit']:continue
        ranked.append((int(bool(match))*3+int(main)*2+int(bool(licence) and not prive.active()),{**row,'article':item['url'],
            'licence':licence or 'Droits non renseignés','credit':row['credit'] or ('Source : '+item.get('source',urlparse(item['url']).hostname)),
            'correspondance':match or 'Image principale de l’article','titre':row['description'] or item['title'],'droits_verifies':bool(licence and row['credit'])}))
    for _,record in sorted(ranked,key=lambda x:-x[0]):yield record

def verified_archive(item,seen):
    """Portrait des deux auteurs cités, jamais une photo de l'événement."""
    from anecdotes_auto.photos_reelles import CACHE
    from media_integrite import read_photo_cache
    text=fold(item['title']+' '+item.get('body',''))
    if not all(re.search(r'\b'+term+r'\b',text) for term in ('lucky luke','morris','goscinny')):
        return None
    title='Morris y Goscinny 1 - Amsterdam - 27051971.jpg'
    path=CACHE/(hashlib.sha256(title.encode()).hexdigest()[:22]+'.jpg')
    notice='https://commons.wikimedia.org/wiki/File:'+title.replace(' ','_')
    meta=read_photo_cache(path,path.with_suffix('.json'),expected_title=title,expected_notice=notice)
    if not meta or (not prive.active() and meta['licence']!='CC0 1.0') or meta['sha256']!='046bc71dbffbe3a0e15a4b1b793a0b68627d7dd118223f166c699ad2273a6790':
        return None
    url=meta.get('image_url','')
    if not _valid_image_url(url) or seen.intersection((url,meta['sha256'],notice)):return None
    seen.update((url,meta['sha256'],notice))
    return path,{'article':item['url'],'notice':notice,'image_url':url,'sha256':meta['sha256'],
                 'licence':meta.get('licence',prive.INCONNU),'licence_url':meta.get('licence_url','https://creativecommons.org/publicdomain/zero/1.0/'),
                 'credit':meta['auteur'],'titre':title,'droits_verifies':True,
                 'correspondance':'Morris et René Goscinny, Amsterdam, 1971 (archive)'}


def resolve(item,folder,session,seen,*,require_rights=False,deadline=None):
    from image_policy import caption_free
    from .recherche_memoire import get,put
    def within_budget():
        if deadline is not None and time.monotonic()>=deadline:
            raise RuntimeError('Fenêtre illustrations terminée')
    within_budget()
    def admissible(record):
        if require_rights:
            # Ne jamais accepter en privé un visuel dont le statut réel est inconnu.
            # La charte sans crédit impose CC0 ou domaine public explicitement documenté.
            label=str(record.get('licence','')).lower()
            uri=str(record.get('licence_url') or '').rstrip('/')
            return caption_free(record) and bool(record.get('credit')) and ((label=='cc0 1.0' and uri=='https://creativecommons.org/publicdomain/zero/1.0') or (label in ('public domain','domaine public') and uri=='https://creativecommons.org/publicdomain/mark/1.0'))
        return prive.active() or caption_free(record)
    archive=verified_archive(item,seen)
    if archive and admissible(archive[1]):return archive
    path=folder/(hashlib.sha256(item['url'].encode()).hexdigest()[:20]+'.jpg')
    try:
        html=fetch(item['url'],session)
        discovered=discover(html,item['url'])
        print('ACTUS_IMAGES_SOURCE',item['url'],len(discovered),'candidats;',sum(bool(license_name(x['licence_url']) and x['credit']) for x in discovered),'licences explicites')
        from itertools import chain
        records=list(chain(source_candidates(html,item),official_candidates(html,item,strict=True) if require_rights else official_candidates(html,item)))
        remembered=get('image',item['url'])
        if remembered and remembered.get('ok'):
            previous_url=remembered['data'].get('image_url')
            records.sort(key=lambda r:r['image_url']!=previous_url)
        for record in records:
            within_budget()
            if not admissible(record) or record['image_url'] in seen:continue
            try:download(session,record,path)
            except (OSError,ValueError,requests.RequestException) as exc:
                print('ACTUS_IMAGE_DOWNLOAD_REFUSE',record['image_url'],str(exc)[:180]);continue
            if record['sha256'] in seen:continue
            seen.update((record['image_url'],record['sha256']))
            put('image',item['url'],True,record)
            return path,record
    except (requests.RequestException,ValueError,TypeError,KeyError):pass
    from .web_images import web_candidates,public_url
    # Les catalogues ISBN ne fournissent aucune licence de réutilisation.
    # En atelier, requêtes directes Commons plutôt que le parcours de pages Web
    # dont les droits sont fréquemment inconnus.
    for record in (() if require_rights else web_candidates(item,session,queries(item))):
        within_budget()
        if not admissible(record) or record['image_url'] in seen or not public_url(record['image_url']):continue
        if BAD_SIGNS.search(record['titre']+' '+record['image_url']):continue
        try:download(session,record,path)
        except (OSError,ValueError,requests.RequestException) as exc:
            print('ACTUS_WEB_IMAGE_REFUSE',record['image_url'],str(exc)[:150]);continue
        if record['sha256'] in seen:continue
        seen.update((record['image_url'],record['sha256']))
        put('image',item['url'],True,record)
        return path,record
    print('ACTUS_IMAGE_MOTS_CLES',item['title'],queries(item))
    for query in (queries(item)[:3] if require_rights else queries(item)):
        within_budget()
        try:
            r=session.get(API,params={'action':'query','generator':'search','gsrsearch':'"'+query+'"',
                'gsrnamespace':6,'gsrlimit':12,'prop':'imageinfo','iiprop':'url|extmetadata',
                'iiurlwidth':1000,'format':'json','formatversion':2},timeout=(4,12))
            r.raise_for_status()
            for page in (r.json().get('query') or {}).get('pages',[]):
                within_budget()
                record=candidate(page,query,item,strict=True) if require_rights else candidate(page,query,item)
                if not record or not admissible(record) or record['notice'] in seen:continue
                try:download(session,record,path)
                except (OSError,ValueError,requests.RequestException):continue
                if record['sha256'] in seen:continue
                seen.update((record['notice'],record['sha256']))
                return path,record
        except (requests.RequestException,ValueError,TypeError,KeyError):continue
    put('image',item['url'],False,{'queries':queries(item),'raison':'aucune correspondance exploitable'})
    raise RuntimeError('Aucun visuel authentique autorisé et pertinent : '+item['title'])

def resolve_all(items,folder,*,session=None,resolved=None,allow_text_only=False):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    session=session or requests.Session()
    session.headers.update({'User-Agent':'Illyadera/1.0 (editorial image verification)'})
    paths={};proofs=[];seen=set()
    for item in items:
        try:
            result=resolved.get(item['url']) if resolved is not None else resolve(item,folder,session,seen)
            if not result:raise RuntimeError('Visuel indisponible')
            path,proof=result
            paths[item['url']]=path;proofs.append(proof)
        except RuntimeError:
            if not allow_text_only:raise
            paths[item['url']]=None
            proofs.append({'article':item['url'],'etat':'SANS_VISUEL','correspondance':'','licence':'','credit':'','notice':'','licence_url':''})
    # Couverture : montage des cinq images validées, aucune image supplémentaire.
    valid=[x for x in items if paths[x['url']] is not None]
    if not valid:
        paths['cover']=None
        return paths,proofs
    cover=Image.new('RGB',(1000,1000),'#30143F')
    for i,item in enumerate(valid):
        if len(valid)==1:box=(0,0,1000,1000)
        elif len(valid)==2:box=(i*500,0,(i+1)*500,1000)
        else:box=(0,0,500,500) if i==0 else [(500,0,1000,500),(0,500,334,1000),(334,500,667,1000),(667,500,1000,1000)][i-1]
        with Image.open(paths[item['url']]) as src:
            cover.paste(ImageOps.fit(src,(box[2]-box[0],box[3]-box[1])),box[:2])
    paths['cover']=folder/'cover.jpg';cover.save(paths['cover'],quality=92)
    return paths,proofs
