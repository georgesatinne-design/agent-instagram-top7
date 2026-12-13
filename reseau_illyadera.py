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
    if prive.active() or (prive.ROOT/'.preparation-privee').exists() or transport or authenticated:
        raise requests.RequestException('Essai sans diffusion : transport Buffer désactivé')

    # Les anciens clients ne peuvent exercer que des doublures sans destination réseau.
    # Les essais de bout en bout fournissent un journal commun explicite.
    from autonomie.quota_buffer import Guichet,Local
    import tempfile
    if 'deletePost' in query:raise requests.RequestException('Suppression interdite')
    journal=kwargs.pop('journal_incidents',None)
    agent=kwargs.pop('agent_quota','SUPERVISION')
    variables=payload.get('variables') or {}
    item=variables.get('input') or variables
    slot=[item.get('channelId'),item.get('dueAt') or item.get('id')]
    op='creer' if mutation else 'page' if variables.get('cursor') else 'file'
    def fixture():
        response=post('https://simulation.invalid',**kwargs)
        return getattr(response,'status_code',200),getattr(response,'headers',{}) or {},response
    with tempfile.TemporaryDirectory() as td:
        store=kwargs.pop('quota_simulation',None)
        if store is None:
            store=Local(Path(td)/'fixture.json')
            store.creer_simulation()
        def execute():
            return Guichet(store).tenter(agent,op,[query,variables],fixture,creneau=slot)
        if mutation and journal is not None:
            from protection_instagram import surveiller
            return surveiller(execute,json.dumps(slot),path=journal)
        return execute()
