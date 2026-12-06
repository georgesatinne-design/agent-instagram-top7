"""Shared, credential-free request budget. Only used by live workflows.

A cache restored across serialized production jobs stores numeric request times
and the server's cooldown. No API responses, credentials or post data are stored.
The cache is an additional conservative client-side budget, not the server quota.
"""
import json,os,re,time
from pathlib import Path
from urllib.parse import urlparse
from datetime import datetime,timezone

# Actual 429 response from the read-only run on 2026-12-06 at 12:05:37 UTC.
INITIAL_UNTIL=datetime(2026,12,20,19,49,31,tzinfo=timezone.utc).timestamp()
WINDOWS=((900,25),(86400,60),(2592000,800))
class BufferCooldown(RuntimeError):pass

def load(path):
    if not path.exists():return {'calls':[],'blocked_until':INITIAL_UNTIL}
    state=json.loads(path.read_text(encoding='utf8'))
    if not isinstance(state,dict) or not isinstance(state.get('calls'),list) or not all(type(t) in (int,float) and 0<=t<1e11 for t in state['calls']) or type(state.get('blocked_until')) not in (int,float):
        raise BufferCooldown('État du budget illisible : aucun appel Buffer')
    return state

def save(path,state):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(state,separators=(',',':')),encoding='utf8')
    tmp.replace(path)

def reserve(path,now):
    state=load(path)
    state['calls']=[t for t in state['calls'] if t>now-2592000]
    if state['blocked_until']>now:
        raise BufferCooldown('Buffer : suspension API jusqu’au '+datetime.fromtimestamp(state['blocked_until'],timezone.utc).isoformat())
    for window,cap in WINDOWS:
        current=sorted(t for t in state['calls'] if t>now-window)
        if len(current)>=cap:
            raise BufferCooldown('Budget local Buffer atteint ; reprise après '+datetime.fromtimestamp(current[-cap]+window,timezone.utc).isoformat())
    # Count before attempting the request, even if it times out.
    state['calls'].append(now);save(path,state)

def observe(path,response,now):
    state=load(path);headers=getattr(response,'headers',{}) or {}
    # Buffer documents RateLimit "policy"; r=remaining; t=reset-seconds.
    raw=str(headers.get('RateLimit',headers.get('ratelimit','')))
    for part in raw.split(','):
        r=re.search(r'(?:^|;)\s*r\s*=\s*(\d+)',part);t=re.search(r'(?:^|;)\s*t\s*=\s*(\d+)',part)
        if r and t and int(r.group(1))==0:
            state['blocked_until']=max(state['blocked_until'],now+int(t.group(1))+5)
    if getattr(response,'status_code',0)==429:
        delay=str(headers.get('Retry-After',headers.get('retry-after','')))
        # If no valid header exists, stop for 24h instead of hammering the API.
        state['blocked_until']=max(state['blocked_until'],now+(int(delay) if delay.isdigit() else 86400)+5)
    save(path,state)

def guarded_post(post,url,*args,**kwargs):
    path=os.getenv('ILLYADERA_BUFFER_BUDGET')
    if not path or urlparse(url).hostname!='api.buffer.com':
        return post(url,*args,**kwargs)
    path=Path(path).expanduser()
    reserve(path,time.time())
    response=post(url,*args,**kwargs)
    observe(path,response,time.time())
    return response
