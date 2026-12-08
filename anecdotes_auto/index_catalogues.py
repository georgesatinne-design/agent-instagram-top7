"""Index de pistes par corpus. Une piste n'est JAMAIS une anecdote publiable."""
import datetime as dt
from urllib.parse import urlencode
from collections import defaultdict
from .catalogue import STATE,read,write
from .catalogues_archives import MET,json_get,norm
import requests

QUERIES=('comic strip','caricature series','illustrated satire','picture story','manga sketchbook','graphic narrative')
def group_records(objects):
    groups=defaultdict(dict)
    for obj in objects:
        if not isinstance(obj,dict) or obj.get('isPublicDomain') is not True:continue
        oid=obj.get('objectID')
        artist=obj.get('artistDisplayName');series=obj.get('portfolio')
        if type(oid) is not int or not isinstance(artist,str) or not isinstance(series,str):continue
        if not 4<=len(artist)<=100 or not 5<=len(series)<=200:continue
        if not obj.get('primaryImageSmall') and not obj.get('primaryImage'):continue
        if not any(x in norm(series+' '+str(obj.get('title',''))) for x in ('comic','caricatur','satir','manga','adventure','syntax','story','histoire')):continue
        key=norm(artist)+'|'+norm(series)
        if not norm(artist) or not norm(series):continue
        groups[key][oid]={'id':oid,'titre':str(obj.get('title',''))[:200],'notice':'https://www.metmuseum.org/art/collection/search/'+str(oid)}
    return {k:list(v.values()) for k,v in groups.items() if len(v)>=3}

def discover(*,state=STATE,session=None,now=None):
    if session is None:
        with requests.Session() as s:return discover(state=state,session=s,now=now)
    now=now or dt.datetime.now(dt.timezone.utc)
    path=state/'pistes_catalogues.json'
    old=read(path,{}) or {}
    cursor=int(old.get('curseur',0))%len(QUERIES)
    query=QUERIES[cursor];objects=[];errors=[]
    try:
        ids=json_get(session,MET+'.1/search?'+urlencode({'q':query,'hasImages':'true','limit':12,'offset':int(old.get('offset',0))})).get('objectIDs') or []
        for oid in ids[:12]:
            if type(oid) is not int:continue
            try:
                obj=json_get(session,MET+'/objects/'+str(oid))
                if obj.get('objectID')==oid:objects.append(obj)
            except (requests.RequestException,ValueError,TypeError,KeyError,RuntimeError) as exc:errors.append(type(exc).__name__)
    except (requests.RequestException,ValueError,TypeError,KeyError,RuntimeError) as exc:errors.append(type(exc).__name__)
    groups=group_records(objects)
    merged=old.get('corpus',{}) if isinstance(old.get('corpus'),dict) else {}
    for key,rows in groups.items():merged[key]=rows
    next_cursor=(cursor+1)%len(QUERIES)
    result={'date':now.isoformat(),'statut':'PISTES_NON_PUBLIABLES','requete':query,'curseur':next_cursor,
        'offset':(int(old.get('offset',0))+12)%120 if next_cursor==0 else int(old.get('offset',0)),
        'corpus':dict(list(merged.items())[-100:]),'nouveaux_corpus':len(groups),'erreurs':errors}
    write(path,result)
    return result
