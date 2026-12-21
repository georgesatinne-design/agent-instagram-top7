"""Reprises bornées pour lectures uniquement. Jamais de répétition de mutation."""
import preparation_privee as prive
import re
from email.utils import parsedate_to_datetime
import time
import os
import json
from pathlib import Path
import requests

TRANSIENT={408,429,500,502,503,504}

def read_request(request,*args,attempts=2,pause=time.sleep,**kwargs):
    if not 1<=attempts<=3:raise ValueError('Nombre de tentatives invalide')
    for i in range(attempts):
        try:
            response=request(*args,**kwargs)
        except (requests.Timeout,requests.ConnectionError):
            if i+1==attempts:raise
            pause(1+i);continue
        if getattr(response,'status_code',200) not in TRANSIENT or i+1==attempts:
            return response
        delay=(getattr(response,'headers',{}) or {}).get('Retry-After')
        if delay is not None:
            try:delay=float(delay)
            except (ValueError,TypeError):return response
            if not 0<=delay<=5:return response
        else:delay=1+i
        if hasattr(response,'close'):response.close()
        pause(delay)

QUOTA=Path(__file__).resolve().parent/'marketing_state'/'quota_buffer.json'

def retry_at(value,now):
    """Retry-After accepte un nombre de secondes ou une date HTTP absolue."""
    if not isinstance(value,str):return None
    value=value.strip()
    if re.fullmatch(r'[0-9]{1,8}',value):
        return int(now)+int(value)+1 if int(value)>0 else None
    try:
        date=parsedate_to_datetime(value)
        if date.tzinfo is None:return None
        timestamp=int(date.timestamp())
        return timestamp+1 if timestamp>now else None
    except (ValueError,TypeError,OverflowError,OSError):return None


def audit_read_allowed(url,query,payload,headers):
    """Exception étroite pour l'audit public: deux documents GraphQL figés.
    Aucun transport autorisé dans l'atelier privé ou une branche de test."""
    from anecdotes_auto.buffer import ORG_QUERY,SCHEDULED_QUEUE_QUERY
    token=os.getenv('BUFFER_API_KEY')
    return bool(os.getenv('ILLYADERA_BUFFER_READ_ONLY')=='1'
        and os.getenv('GITHUB_ACTIONS')=='true'
        and os.getenv('GITHUB_REF')=='refs/heads/main'
        and os.getenv('GITHUB_REPOSITORY')=='georgesatinne-design/agent-instagram-top7'
        and not prive.active() and not (prive.ROOT/'.preparation-privee').exists()
        and url=='https://api.buffer.com' and token
        and headers.get('Authorization')=='Bearer '+token
        and isinstance(payload,dict) and set(payload)=={'query','variables'}
        and payload.get('query')==query and query in (ORG_QUERY,SCHEDULED_QUEUE_QUERY))


def graphql_request(post,url,*,query,**kwargs):
    # Verrou du transport réel pendant la qualification, lectures comprises.
    from protection_instagram import prevol
    transport=(post is requests.post or isinstance(getattr(post,'__self__',None),requests.Session)
               or getattr(post,'__module__','').startswith('requests.'))
    payload=kwargs.get('json') or {}
    real_token=os.getenv('BUFFER_API_KEY')
    authenticated=bool(real_token and payload and kwargs.get('headers',{}).get('Authorization')=='Bearer '+real_token)
    mutation=bool(re.search(r'\bmutation\b',query))
    if (transport or authenticated) and mutation:
        variables=payload.get('variables') or {}
        reasons=prevol(variables.get('input') or variables)
        if reasons:
            raise requests.RequestException('Essai sans diffusion : transport Buffer désactivé — '+', '.join(reasons))
    audit_read=audit_read_allowed(url,query,payload,kwargs.get('headers',{})) if authenticated and not mutation else False
    if prive.active() or (prive.ROOT/'.preparation-privee').exists() or ((transport or authenticated) and not audit_read):
        raise requests.RequestException('Essai sans diffusion : transport Buffer désactivé')
    # La limite est commune au compte. Aucun jeton ni contenu de publication dans le journal.
    token=os.getenv('BUFFER_API_KEY')
    live=(url=='https://api.buffer.com' and os.getenv('GITHUB_ACTIONS')=='true'
          and os.getenv('GITHUB_REF')=='refs/heads/main' and token
          and kwargs.get('headers',{}).get('Authorization')=='Bearer '+token)
    if live and QUOTA.exists():
        until=json.loads(QUOTA.read_text(encoding='utf8'))['retry_at']
        if type(until) is not int:raise ValueError('Journal quota Buffer invalide')
        if until>time.time():
            raise requests.HTTPError('Quota Buffer en attente jusqu’au '+time.strftime('%Y-%m-%d %H:%M UTC',time.gmtime(until)))
    journal=kwargs.pop('journal_incidents',None)
    if mutation and payload and journal is not None:
        from protection_instagram import surveiller
        variables=payload.get('variables') or {}
        item=variables.get('input') or variables
        # Changer la légende ne crée pas un nouveau créneau.
        key=[item.get('channelId'),item.get('dueAt') or item.get('id')]
        response=surveiller(lambda:post(url,**kwargs),json.dumps(key),path=journal)
    elif audit_read:
        # Un seul appel par page ; aucune répétition d'un 429.
        response=lire_buffer(post,url,**kwargs)
    else:
        response=_request_once_or_read(post,url,query=query,**kwargs)
    if live and not audit_read and response.status_code==429 and os.getenv('ILLYADERA_DURABLE_JOURNAL')=='1':
        from journal_publication import checkpoint
        from media_integrite import atomic_bytes
        value=response.headers.get('Retry-After','')
        until=retry_at(value,time.time())
        if until is not None:
            QUOTA.parent.mkdir(parents=True,exist_ok=True)
            state=json.loads(QUOTA.read_text()) if QUOTA.exists() else {}
            atomic_bytes(QUOTA,json.dumps(dict(state,retry_at=until)).encode())
            checkpoint(QUOTA)
    return response

def _request_once_or_read(post,url,*,query,**kwargs):
    # Seules les opérations explicitement déclarées query sont réessayables.
    # Les mutations, opérations anonymes ou documents mixtes restent à un appel.
    clean=query.strip()
    if re.match(r'^query\s+[A-Za-z_]',clean) and not re.search(r'\b(?:mutation|subscription)\b',clean):
        return read_request(post,url,**kwargs)
    return post(url,**kwargs)


def budget_buffer(state,now,run,revision,*,bilan=None):
    """Réserver avant lecture. Toute interruption laisse le verrou en place."""
    if not re.fullmatch(r'[0-9]+-[0-9]+',run) or not re.fullmatch(r'[1-9][0-9]{0,8}',revision):
        raise ValueError('Confirmation de clé requise')
    calls=state.get('appels',[])
    until=state.get('retry_at',0)
    if (type(until) is not int or not isinstance(calls,list)
            or any(type(t) is not int or not 0<t<=now for t in calls)):
        raise ValueError('Journal quota invalide')
    pending=state.get('reservation')
    if bilan is not None:
        count,status,retry=bilan
        if (pending!=run or not 1<=count<=16 or len(calls)<16
                or status not in (200,401,403,429) or retry<0):
            raise ValueError('Bilan Buffer incohérent')
        result=dict(state,appels=calls[:-16]+[now]*count,retry_at=max(until,retry))
        del result['reservation']
        if status in (401,403):result['cle_refusee']=int(revision)
        if status==429 and not retry:result['retry_at']=now+86400
        return result
    if pending or until>now or int(revision)<=state.get('cle_refusee',0):
        raise ValueError('Audit suspendu : vérifier la clé, la réservation et Retry-After')
    calls=[t for t in calls if t>now-30*86400]
    # Organisation + 15 pages au maximum. Budget global conservateur pour le canal.
    if len(calls)+16>600 or sum(t>now-86400 for t in calls)+16>20:
        raise ValueError('Budget Buffer en attente')
    return dict(state,appels=calls+[now]*16,retry_at=until,reservation=run)


def audit_id():
    return os.environ['GITHUB_RUN_ID']+'-'+os.environ['GITHUB_RUN_ATTEMPT']


def journal_audit(fin=False):
    from media_integrite import atomic_bytes
    from journal_publication import checkpoint
    state=json.loads(QUOTA.read_text()) if QUOTA.exists() else {}
    bilan=None
    if fin:
        bilan=tuple(int(os.environ[k]) for k in ('APPELS','STATUT','REPRISE'))
    result=budget_buffer(state,int(time.time()),audit_id(),os.environ['REVISION_CLE'],bilan=bilan)
    QUOTA.parent.mkdir(parents=True,exist_ok=True)
    atomic_bytes(QUOTA,json.dumps(result).encode())
    checkpoint(QUOTA)


_appels_audit=0


def lire_buffer(post,url,**kwargs):
    global _appels_audit
    if (_appels_audit>=16 or not QUOTA.exists()
            or json.loads(QUOTA.read_text()).get('reservation')!=audit_id()):
        raise requests.RequestException('Réservation Buffer absente ou épuisée')
    _appels_audit+=1
    # Invalider les sorties de la page précédente avant tout transport incertain.
    with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf8') as out:
        print('appels=',file=out)
    response=post(url,allow_redirects=False,**kwargs)
    status=response.status_code
    if status in (200,401,403,429):
        retry=retry_at(response.headers.get('Retry-After',''),time.time()) or 0
        with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf8') as out:
            print(f'appels={_appels_audit}\nstatut={status}\nreprise={retry}',file=out)
    return response
