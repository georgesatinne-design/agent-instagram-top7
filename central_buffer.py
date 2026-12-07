"""Single transport boundary for every Buffer operation of the central cycle.
Short-lived successful read coalescing, fresh complete queue before mutation.
No cache shared between independent runner executions; no optimistic writes.
Only aggregate request counts may leave the temporary session directory.
"""
from __future__ import annotations
import copy,datetime as dt,fcntl,hashlib,json,os,re,time
from pathlib import Path
from urllib.parse import urlparse
import requests
from buffer_budget import guarded_post

QUEUE="""query ScheduledQueue($organizationId: OrganizationId!, $channelId: ChannelId!, $cursor: String) {
          posts(first: 40, after: $cursor, input: {
            organizationId: $organizationId,
            filter: {status: [scheduled], channelIds: [$channelId]}
          }) {
            pageInfo {hasNextPage endCursor}
            edges {node {id text dueAt status channelId metadata { ... on InstagramPostMetadata { type } }}}
          }
        }"""
ORG="""query Organizations { account { organizations { id } } }"""
TTL=75
class CentralBufferError(RuntimeError):pass

def parse(value):
    d=dt.datetime.fromisoformat(str(value).replace('Z','+00:00'))
    if d.tzinfo is None:raise CentralBufferError('Date Buffer sans fuseau')
    return d.astimezone(dt.timezone.utc)

def key(query,variables):
    return hashlib.sha256(json.dumps([re.sub(r'\s+','',query),variables],sort_keys=True).encode()).hexdigest()

def write(path,value):
    tmp=path.with_suffix('.tmp')
    fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
    with os.fdopen(fd,'w',encoding='utf8') as handle:json.dump(value,handle,ensure_ascii=False)
    os.replace(tmp,path)

def read(path):
    if not path.exists():return {'cache':{},'reads':0,'mutations':0,'saved_reads':0,'halt':False}
    value=json.loads(path.read_text(encoding='utf8'))
    if not isinstance(value,dict) or not isinstance(value.get('cache'),dict):raise CentralBufferError('Session centrale illisible')
    return value

def response(body):
    r=requests.Response();r.status_code=200;r._content=json.dumps(body).encode();r.headers['Content-Type']='application/json';return r

def valid_body(r):
    if r.status_code!=200:return None
    try:body=r.json()
    except (ValueError,TypeError):return None
    return body if isinstance(body,dict) and not body.get('errors') and isinstance(body.get('data'),dict) else None

def queue_from(body,channel):
    try:
        page=body['data']['posts']
        if page['pageInfo']['hasNextPage'] is not False or not isinstance(page['edges'],list):raise ValueError()
        rows=[]
        for edge in page['edges']:
            p=edge['node']
            if p['status']!='scheduled' or p['channelId']!=channel or not isinstance(p['text'],str) or not isinstance(p['id'],str) or not p['id']:raise ValueError()
            parse(p['dueAt']);rows.append({k:p.get(k) for k in ('id','text','dueAt','status','channelId','metadata')})
        if len({p['id'] for p in rows})!=len(rows) or len(rows)>10:raise ValueError()
        return sorted(rows,key=lambda x:x['id'])
    except (KeyError,TypeError,ValueError,AttributeError):raise CentralBufferError('File incomplète ou au-delà de dix posts')

def is_story(p):return str((p.get('metadata') or {}).get('type','')).lower()=='story'
def same_day(a,b):
    from calendrier_editorial import PARIS
    return parse(a).astimezone(PARIS).date()==parse(b).astimezone(PARIS).date()

def validate_mutation(operation,payload,rows,channel):
    if not isinstance(payload,dict):raise CentralBufferError('Mutation sans données')
    if operation not in ('createPost','editPost','deletePost'):raise CentralBufferError('Mutation non autorisée')
    old=next((p for p in rows if p['id']==payload.get('id')),None)
    if operation!='createPost' and old is None:raise CentralBufferError('Post à modifier absent')
    if operation=='deletePost':
        # The format adapter has already checked its own durable journal and exact identity.
        # Independently forbid deletion of another format at the central boundary.
        from audit_buffer import category
        if not (is_story(old) or category(old['text'])=='ANECDOTE'):raise CentralBufferError('Suppression non autorisée')
        return
    if operation=='createPost' and (payload.get('channelId')!=channel or len(rows)>=10):raise CentralBufferError('Canal incorrect ou file pleine')
    due=payload.get('dueAt') or (old or {}).get('dueAt')
    if not due or parse(due)<=dt.datetime.now(dt.timezone.utc):raise CentralBufferError('Créneau passé')
    if payload.get('schedulingType')!='automatic':raise CentralBufferError('Programmation non automatique')
    meta=(payload.get('metadata') or {}).get('instagram') or {}
    typ=meta.get('type') or ((old or {}).get('metadata') or {}).get('type')
    if typ not in ('post','story','reel'):raise CentralBufferError('Format Instagram non autorisé')
    if operation=='editPost' and parse(due)!=parse(old['dueAt']):raise CentralBufferError('Modification de date interdite')
    from audit_buffer import category
    from calendrier_editorial import validate_slot,PARIS
    if typ=='story':
        local=parse(due).astimezone(PARIS)
        if (local.hour,local.minute,local.second)!=(20,0,0):raise CentralBufferError('Horaire story incorrect')
    else:
        kind=category(payload.get('text') or (old or {}).get('text',''))
        if kind=='AUTRE':raise CentralBufferError('Catégorie non reconnue')
        validate_slot(kind,due,check_margin=operation=='createPost')
    if any(p['id']!=(old or {}).get('id') and is_story(p)==(typ=='story') and same_day(p['dueAt'],due) for p in rows):
        raise CentralBufferError('Un contenu occupe déjà ce créneau')

def request(post,url,*args,**kwargs):
    session=os.getenv('ILLYADERA_CENTRAL_SESSION')
    if urlparse(url).hostname!='api.buffer.com':return post(url,*args,**kwargs)
    # Live GitHub credentials may only be used inside the central job.
    auth=(kwargs.get('headers') or {}).get('Authorization','')
    credential=os.getenv('BUFFER_API_KEY','')
    if not session:
        if os.getenv('GITHUB_ACTIONS')=='true' and os.getenv('GITHUB_REF')=='refs/heads/main' and credential and auth=='Bearer '+credential:
            raise CentralBufferError('Accès Buffer direct interdit hors gestionnaire central')
        return guarded_post(post,url,*args,**kwargs)
    if not credential or auth!='Bearer '+credential:
        # Tests with injected fake transport do not share live session state.
        return guarded_post(post,url,*args,**kwargs)
    path=Path(session);path.parent.mkdir(parents=True,exist_ok=True)
    data=kwargs.get('json') or {};query=str(data.get('query',''));variables=data.get('variables') or {}
    channel=os.getenv('BUFFER_CHANNEL_ID','')
    if not channel:raise CentralBufferError('Canal central absent')
    with open(path.with_suffix('.lock'),'a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        state=read(path);now=time.time()
        def send(q,v,mutation=False):
            state['mutations' if mutation else 'reads']+=1;write(path,state)
            return guarded_post(post,url,*args,**{**kwargs,'json':{'query':q,'variables':v}})
        if re.match(r'^\s*query\s+\w+',query) and not re.search(r'\b(?:mutation|subscription)\b',query):
            cacheable=bool(re.search(r'\bstatus\s*:\s*\[\s*scheduled\s*\]',query)) or bool(re.fullmatch(r'\s*query\s+\w+\s*\{\s*account\s*\{\s*organizations\s*\{\s*id\s*\}\s*\}\s*\}\s*',query))
            token=key(query,variables)
            item=state['cache'].get(token)
            if cacheable and item and now-item['at']<=TTL:
                state['saved_reads']+=1;write(path,state);return response(item['body'])
            r=send(query,variables);body=valid_body(r)
            if body is not None and cacheable:
                page=body['data'].get('posts')
                if page is None or (isinstance(page,dict) and (page.get('pageInfo') or {}).get('hasNextPage') is False):
                    state['cache'][token]={'at':now,'body':body}
                if re.match(r'\s*query\s+ScheduledQueue\b',query) and variables.get('channelId')==channel and not variables.get('cursor'):
                    state['queue']=queue_from(body,channel)
                write(path,state)
            return r
        match=re.match(r'^\s*mutation\s+\w+\s*\([^)]*\)\s*\{\s*(createPost|editPost|deletePost)\b',query)
        if not match or state.get('halt'):raise CentralBufferError('Mutation bloquée ou session à réconcilier')
        # Never use an expired or incomplete cached queue to authorize a write.
        org=os.getenv('BUFFER_ORGANIZATION_ID','') or variables.get('organizationId')
        if not org:
            r=send(ORG,{});body=valid_body(r)
            if not body:raise CentralBufferError('Organisation Buffer non confirmée')
            ids=[p.get('id') for p in body['data']['account']['organizations'] if p.get('id')]
            if len(ids)!=1:raise CentralBufferError('Organisation Buffer ambiguë')
            org=ids[0]
        q=send(QUEUE,{'organizationId':org,'channelId':channel,'cursor':None})
        body=valid_body(q)
        if not body:raise CentralBufferError('File fraîche non vérifiable')
        rows=queue_from(body,channel)
        if 'queue' in state and state['queue']!=rows:
            state['cache']={};state['queue']=rows;write(path,state)
            raise CentralBufferError('File modifiée avant mutation ; aucune écriture')
        if 'queue' not in state:
            state['queue']=rows;write(path,state)
            raise CentralBufferError('Aucune observation complète préalable ; aucune écriture')
        validate_mutation(match.group(1),variables.get('input'),rows,channel)
        # Mark uncertainty before the network call. No automatic replay after a lost response.
        state['cache']={};state.pop('queue',None);state['halt']=True;write(path,state)
        r=send(query,variables,mutation=True);body=valid_body(r)
        entry=(body or {}).get('data',{}).get(match.group(1)) or {}
        saved=entry.get('post') or {}
        success=(match.group(1)=='deletePost' and entry.get('__typename')=='DeletePostSuccess' and entry.get('id')==variables['input'].get('id')) or (match.group(1)!='deletePost' and not entry.get('message') and saved.get('id') and saved.get('status')=='scheduled' and saved.get('dueAt') and parse(saved['dueAt'])==parse(variables['input']['dueAt']) and (match.group(1)!='editPost' or saved['id']==variables['input'].get('id')))
        if success:state['halt']=False
        write(path,state);return r

def summary(path):
    s=read(Path(path))
    return {k:s[k] for k in ('reads','mutations','saved_reads','halt')}
