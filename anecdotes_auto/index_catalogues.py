"""Index de pistes par corpus. Une piste n'est JAMAIS une anecdote publiable."""
import datetime as dt
import argparse
import json
from pathlib import Path
from urllib.parse import urlencode
from collections import defaultdict
from .catalogue import STATE,read,write
from .catalogues_archives import MET,json_get,norm
import requests

QUERIES=('caricature','caricatures','metamorphoses','satire','comic strip','manga','picture story','illustrated book')
def group_records(objects,*,minimum=3):
    groups=defaultdict(dict)
    for obj in objects:
        if not isinstance(obj,dict) or obj.get('isPublicDomain') is not True:continue
        oid=obj.get('objectID')
        artist=obj.get('artistDisplayName');series=obj.get('portfolio')
        if type(oid) is not int or not isinstance(artist,str) or not isinstance(series,str):continue
        if not 4<=len(artist)<=100 or not 5<=len(series)<=200:continue
        if not obj.get('primaryImageSmall') and not obj.get('primaryImage'):continue
        if not any(x in norm(series+' '+str(obj.get('title',''))) for x in ('comic','caricatur','satir','manga','adventure','syntax','story','histoire','metamorphos','charivari','recueil','feuilleton')):continue
        key=norm(artist)+'|'+norm(series)
        if not norm(artist) or not norm(series):continue
        groups[key][oid]={'id':oid,'titre':str(obj.get('title',''))[:200],'notice':'https://www.metmuseum.org/art/collection/search/'+str(oid)}
    return {k:list(v.values()) for k,v in groups.items() if len(v)>=minimum}

def merge_groups(*collections):
    merged={}
    for collection in collections:
        if not isinstance(collection,dict):continue
        for key,rows in collection.items():
            if not isinstance(key,str) or len(key)>301 or not isinstance(rows,list):continue
            entries=merged.setdefault(key,{})
            for row in rows[:30]:
                if not isinstance(row,dict):continue
                oid=row.get('id');title=row.get('titre')
                if type(oid) is not int or oid<=0 or not isinstance(title,str):continue
                entries[oid]={'id':oid,'titre':title[:200],
                    'notice':'https://www.metmuseum.org/art/collection/search/'+str(oid)}
            if not entries:merged.pop(key,None)
    # Complete groups take precedence over incomplete hints within the budget.
    ranked=sorted(merged,key=lambda key:len(merged[key])>=3)
    return {key:list(merged[key].values())[-30:] for key in ranked[-100:]}

def discover(*,state=STATE,session=None,now=None):
    if session is None:
        with requests.Session() as s:return discover(state=state,session=s,now=now)
    now=now or dt.datetime.now(dt.timezone.utc)
    path=Path(state)/'pistes_catalogues.json'
    old=read(path,{}) or {}
    cursor=int(old.get('curseur',0))%len(QUERIES)
    query=QUERIES[cursor];objects=[];errors=[];total=0;ids=[]
    try:
        params={'q':query,'hasImages':'true','limit':12,'offset':int(old.get('offset',0))}
        if query!='manga':params['departmentId']=9
        response=json_get(session,MET+'.1/search?'+urlencode(params))
        ids=response.get('objectIDs') or [];total=response.get('total',len(ids))
        for oid in ids[:12]:
            if type(oid) is not int:continue
            try:
                obj=json_get(session,MET+'/objects/'+str(oid))
                if obj.get('objectID')==oid:objects.append(obj)
            except (requests.RequestException,ValueError,TypeError,KeyError,RuntimeError) as exc:errors.append(type(exc).__name__)
    except (requests.RequestException,ValueError,TypeError,KeyError,RuntimeError) as exc:errors.append(type(exc).__name__)
    # Retain bounded partial groups across pages. These are discovery hints,
    # never verified editorial facts or a source of publication permissions.
    partial=old.get('groupes_partiels',{})
    complete=old.get('corpus',{})
    merged=merge_groups(complete,partial,group_records(objects,minimum=1))
    groups={key:rows for key,rows in merged.items() if len(rows)>=3}
    before=set(complete) if isinstance(complete,dict) else set()
    partial={key:rows for key,rows in merged.items() if len(rows)<3}
    next_cursor=(cursor+1)%len(QUERIES)
    result={'date':now.isoformat(),'statut':'PISTES_NON_PUBLIABLES','requete':query,'curseur':next_cursor,
        'offset':(int(old.get('offset',0))+12)%120 if next_cursor==0 else int(old.get('offset',0)),
        'corpus':groups,'groupes_partiels':partial,'nouveaux_corpus':len(set(groups)-before),'objets_total':total,'identifiants_recus':len(ids),'notices_examinees':len(objects),'notices_avec_serie':sum(bool(x.get('portfolio')) for x in objects),'erreurs':errors}
    write(path,result)
    return result

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--state',type=Path,default=STATE)
    args=cli.parse_args()
    print(json.dumps(discover(state=args.state),ensure_ascii=False))
