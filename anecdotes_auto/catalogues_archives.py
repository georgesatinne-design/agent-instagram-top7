"""Archives d'abord : collecter des objets de catalogue, jamais des images de moteur web.

Modèle GLAM : identité stable -> notice -> droits -> fichier -> corpus -> rendu.
Contrats publics Met Open Access, Art Institute API/IIIF et LOC JSON.
Les recettes définissent le lien narratif, pas des URL de photographies à deviner.
"""
import json,re,unicodedata
import datetime as dt
import hashlib
from pathlib import Path
from urllib.parse import urlencode,urlparse
import requests
from .catalogue import STATE,read,write,fingerprint
from .photos_reelles import PhotosIndisponibles,_phash
from .archives_institutionnelles import file_for
CACHE=STATE/'photos_authentiques'/'catalogues_v1'
PARTIAL='archives_partielles.json'
UA='Illyadera/3.0 (documentary collection research)'
MET='https://collectionapi.metmuseum.org/public/collection/v1'
AIC='https://api.artic.edu/api/v1'
LOC='https://www.loc.gov'
RECIPES={
 'grandville-animaux-societe':{'author':'Grandville','title':'Metamorphoses','series':'Metamorphoses of the Day','met':[812779,831064,812761]},
 'rowlandson-syntax-feuilleton':{'author':'Rowlandson','title':'Syntax','series':'Syntax','met':[823944,823945,823967,823964,852110,852109]},
 'little-nemo-reves-journal':{'author':'McCay','creator':'Winsor McCay (mort en 1934)','title':'Little Nemo','loc':[
    ('2004672673','05788',1909),('2009616051','59752',1908),('2003675426','03302',1910),('2009616052','13285',1909)]},
 'buster-brown-seconde-carriere':{'author':'Outcault','creator':'Richard F. Outcault (mort en 1928)','title':'Buster Brown','loc':[
    ('2004676895','06589',1914),('2011660275','04632',1916),('2009616099','',1923),('2015646291','43032',1906)]},
 'daumier-macaire-metiers':{'author':'Daumier','title':'Robert Macaire','series':'Caricaturana','met':[639372,639412,639308,639458,639561,757743,757730]},
 'hokusai-manga-carnets':{'author':'Hokusai','title':'Hokusai','series':'manga','met':[57679,57682,57686,57687,57741,57742]},
 'hogarth-gravures-incendie':{'author':'Hogarth','title':'Harlot','series':'Harlot','met':[399540,399542,399545,399547,399551]},
 'hogarth-heritage-huit-images':{'author':'Hogarth','title':'Rake','series':'Rake','met':[401576,401573,399561]},
}
def norm(value):
    return ' '.join(re.findall(r'[a-z0-9]+',''.join(c for c in unicodedata.normalize('NFKD',str(value).lower()) if not unicodedata.combining(c))))
def contains(value,term):
    return norm(term) in norm(value)
def json_get(session,url):
    with session.get(url,headers={'User-Agent':UA,'Accept':'application/json'},timeout=(5,15),stream=True,allow_redirects=False) as response:
        if response.status_code!=200:raise PhotosIndisponibles('Catalogue HTTP '+str(response.status_code))
        data=bytearray()
        for part in response.iter_content(65536):
            data.extend(part)
            if len(data)>4_000_000:raise PhotosIndisponibles('Notice trop volumineuse')
    return json.loads(data)
def met_record(obj,recipe):
    oid=obj.get('objectID')
    title=obj.get('title','')
    if type(oid) is not int or obj.get('isPublicDomain') is not True:return None
    if not contains(obj.get('artistDisplayName',''),recipe['author']) or not contains(title+' '+str(obj.get('portfolio','')),recipe['title']):return None
    if not contains(title+' '+str(obj.get('portfolio','')),recipe['series']):return None
    urls=[u for u in (obj.get('primaryImageSmall'),obj.get('primaryImage')) if isinstance(u,str) and urlparse(u).hostname=='images.metmuseum.org']
    if not urls:return None
    return {'id':'met:'+str(oid),'notice':'https://www.metmuseum.org/art/collection/search/'+str(oid),'title':title,'author':obj['artistDisplayName'],'licence':'CC0 1.0','urls':list(dict.fromkeys(urls))}
def aic_record(obj,recipe):
    title=obj.get('title','');oid=obj.get('id');img=obj.get('image_id')
    if type(oid) is not int or obj.get('is_public_domain') is not True or not isinstance(img,str) or not re.fullmatch(r'[0-9a-f-]{36}',img):return None
    if not contains(obj.get('artist_title',''),recipe['author']) or not contains(title,recipe['title']) or not contains(title,recipe['series']):return None
    return {'id':'aic:'+str(oid),'notice':'https://www.artic.edu/artworks/'+str(oid),'title':title,'author':obj['artist_title'],'licence':'CC0 1.0','urls':['https://www.artic.edu/iiif/2/'+img+'/full/1686,/0/default.jpg']}
def loc_record(data,recipe,oid,digital,year):
    item=data.get('item') or {}
    title=item.get('title') or data.get('title') or ''
    rights=item.get('rights_advisory') or []
    creators=item.get('contributors') or item.get('creator') or item.get('names') or data.get('contributors') or []
    if not contains(title,recipe['title']) or not contains(creators,recipe['author']):return None
    if not contains(rights,'No known restrictions on publication'):return None
    dates=str(item.get('date') or item.get('created_published') or item.get('dates') or '')
    years=[int(y) for y in re.findall(r'\b(?:18|19)\d{2}\b',dates)]
    if not years or max(years)>1929:return None
    # Follow image_url and resource file links actually supplied by the item.
    def urls(value):
        if isinstance(value,str):
            if value.startswith('//'):value='https:'+value
            p=urlparse(value)
            if (p.scheme=='https' and p.hostname in ('tile.loc.gov','cdn.loc.gov')
                    and not p.username and not p.password and p.port in (None,443)
                    and p.path.lower().endswith(('.jpg','.jpeg'))):
                yield value
        elif isinstance(value,list):
            for x in value:yield from urls(x)
        elif isinstance(value,dict):
            for x in value.values():yield from urls(x)
    images=list(dict.fromkeys(urls([data.get('image_url',[]),item.get('image_url',[]),data.get('resources',[])])))
    if digital:
        images=[u for u in images if re.search(r'/'+re.escape(digital)+r'(?:[a-z]|\b|_)',urlparse(u).path,re.I)]
    images.sort(key=lambda u:('150px' in u or 'thumb' in u,not u.endswith('v.jpg')))
    if not images:return None
    return {'id':'loc:'+oid,'notice':LOC+'/item/'+oid+'/','title':str(title),'author':recipe['creator'],
        'licence':'Domaine public — œuvre ancienne; LOC sans restriction connue',
        'urls':images[:4]}
def records(session,recipe):
    if 'loc' in recipe:
        for oid,digital,year in recipe['loc']:
            try:
                row=loc_record(json_get(session,LOC+'/item/'+oid+'/?fo=json'),recipe,oid,digital,year)
                if row:yield row
            except (requests.RequestException,ValueError,TypeError,KeyError,PhotosIndisponibles) as exc:
                print('CATALOGUE_LOC',oid,type(exc).__name__,flush=True)
        return
    seen=set()
    # Seed IDs from public catalogues, then expand through official search.
    def met_rows(ids):
        for oid in ids:
            if type(oid) is not int or oid in seen:continue
            seen.add(oid)
            try:
                row=met_record(json_get(session,MET+'/objects/'+str(oid)),recipe)
                if row:yield row
            except (requests.RequestException,ValueError,TypeError,KeyError,PhotosIndisponibles) as exc:
                print('CATALOGUE_MET',oid,type(exc).__name__,flush=True)
    yield from met_rows(recipe['met'])
    try:
        params=urlencode({'q':recipe['title'],'hasImages':'true','limit':12,'offset':0})
        ids=json_get(session,MET+'.1/search?'+params).get('objectIDs') or []
        yield from met_rows(ids[:12])
    except (requests.RequestException,ValueError,TypeError,KeyError,PhotosIndisponibles):pass
    try:
        params=urlencode({'q':recipe['title'],'query[term][is_public_domain]':'true','limit':20,
            'fields':'id,title,artist_title,image_id,is_public_domain'})
        for obj in json_get(session,AIC+'/artworks/search?'+params).get('data',[]):
            row=aic_record(obj,recipe)
            if row:yield row
    except (requests.RequestException,ValueError,TypeError,KeyError,PhotosIndisponibles):pass
def recipe_fingerprint(fact):
    recipe=RECIPES.get(fact['id'])
    if recipe is None:return None
    return hashlib.sha256(json.dumps(recipe,sort_keys=True).encode()).hexdigest()

def restore_partial(fact,state,now,record):
    from .stock_reutilisable import pack
    try:
        if record['empreinte_recette']!=recipe_fingerprint(fact) or not record['empreinte_recette']:return None
        if record['empreinte_fait']!=fingerprint(fact):return None
        if not dt.timedelta(0)<=now-dt.datetime.fromisoformat(record['date_controle'])<dt.timedelta(days=7):return None
        rows=record['medias']
        if not 1<=len(rows)<=2:return None
        files=[Path(state)/r['fichier'] for r in rows];proofs=[r['preuve'] for r in rows]
        if [p['page'] for p in proofs]!=[1,3][:len(rows)]:return None
        if not pack(fact,files,proofs,state,minimum=1):return None
        return files,proofs
    except (OSError,ValueError,TypeError,KeyError,AttributeError):return None

def resolve(fact,*,session=None,cache=None):
    if session is None:
        with requests.Session() as shared:return resolve(fact,session=shared,cache=cache)
    recipe=RECIPES.get(fact['id'])
    if recipe is None:raise PhotosIndisponibles('Aucun corpus institutionnel associé')
    state=Path(STATE if cache is None else cache)
    cache=Path(cache or CACHE);cache.mkdir(parents=True,exist_ok=True)
    now=dt.datetime.now(dt.timezone.utc)
    partials=read(state/PARTIAL,{}) or {};previous=partials.get(fact['id'],{})
    restored=restore_partial(fact,state,now,previous)
    files,proofs=restored if restored else ([],[])
    hashes=[_phash(p) for p in files];origins={p['famille_source'] for p in proofs}
    from .stock_reutilisable import pack
    for row in records(session,recipe):
        if row['id'] in origins:continue
        for url in row['urls']:
            try:
                file,meta=file_for(session,url,row['notice'],row['licence'],row['author'],row['title'],cache)
                h=_phash(file)
                if any((h^x).bit_count()<=6 for x in hashes):break
                page=(1,3,4)[len(files)]
                proofs.append({**meta,'page':page,'role':'ARCHIVE ORIGINALE','pertinence':'Document original du corpus '+recipe['title']+' : '+row['title'],
                    'famille_source':row['id'],'fact_id':fact['id'],'epoque':'historique'})
                files.append(file);hashes.append(h);origins.add(row['id'])
                if len(files)<3:
                    packed=pack(fact,files,proofs,state,minimum=1)
                    if packed:
                        partials[fact['id']]={**packed,'empreinte_recette':recipe_fingerprint(fact),
                            'date_controle':previous['date_controle'] if restored else now.isoformat()}
                        write(state/PARTIAL,partials)
                break
            except (requests.RequestException,ValueError,OSError,PhotosIndisponibles) as exc:
                print('CATALOGUE_IMAGE',row['id'],type(exc).__name__,flush=True)
        if len(files)==3:
            if fact['id'] in partials:
                partials.pop(fact['id']);write(state/PARTIAL,partials)
            return files,proofs
    raise PhotosIndisponibles('Corpus catalogue '+fact['id']+' : '+str(len(files))+'/3 archives')
