"""Reprises bornées pour lectures uniquement. Jamais de répétition de mutation."""
import re
import time
import requests

TRANSIENT={408,429,500,502,503,504}

def read_request(request,*args,attempts=2,pause=time.sleep,stop_on_rate_limit=False,**kwargs):
    if not 1<=attempts<=3:raise ValueError('Nombre de tentatives invalide')
    for i in range(attempts):
        try:
            response=request(*args,**kwargs)
        except (requests.Timeout,requests.ConnectionError):
            if i+1==attempts:raise
            pause(1+i);continue
        if stop_on_rate_limit and getattr(response,'status_code',200)==429:return response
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

def graphql_request(post,url,*,query,**kwargs):
    # Seules les opérations explicitement déclarées query sont réessayables.
    # Les mutations, opérations anonymes ou documents mixtes restent à un appel.
    from central_buffer import request as guarded_post
    def counted(url,**kw):return guarded_post(post,url,**kw)
    clean=query.strip()
    if re.match(r'^query\s+[A-Za-z_]',clean) and not re.search(r'\b(?:mutation|subscription)\b',clean):
        return read_request(counted,url,stop_on_rate_limit=True,**kwargs)
    return counted(url,**kwargs)
