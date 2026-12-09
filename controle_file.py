"""Contrôle final en lecture seule du canal Buffer."""
from calendrier_editorial import parse_due,validate_slot
from anecdotes_auto.buffer import Buffer,is_story,is_automatic

def final_guard(kind,due,*,api_key,channel_id,post,expected_id=None,buffer=None,now=None,expected_anecdote_text=None):
    if expected_anecdote_text is not None and (kind!='ACTUS' or not expected_id or not isinstance(expected_anecdote_text,str) or not expected_anecdote_text.strip()):
        raise ValueError('Remplacement prioritaire non autorisé')
    exact=validate_slot(kind,due,now=now,check_margin=expected_id is None)
    target=parse_due(exact).date()
    buf=buffer if buffer is not None else Buffer(api_key=api_key,channel_id=channel_id,post=post)
    posts=buf.list_scheduled()
    if not isinstance(posts,list) or len(posts)>10:
        raise RuntimeError('File Buffer non vérifiable ou au-delà du plafond gratuit')
    if any(not isinstance(p,dict) or not p.get('id') or p.get('status')!='scheduled' or not isinstance(p.get('text'),str) for p in posts):
        raise RuntimeError('File Buffer incomplète')
    if len({p['id'] for p in posts})!=len(posts):raise RuntimeError('Identifiants Buffer dupliqués')
    same_day=[p for p in posts if not is_story(p) and parse_due(p['dueAt']).date()==target]
    if expected_id:
        if len(same_day)!=1 or same_day[0]['id']!=expected_id or parse_due(same_day[0]['dueAt'])!=parse_due(exact):
            raise RuntimeError('Créneau ou identité modifiés avant édition')
        from audit_buffer import category
        p=same_day[0]
        if (not is_automatic(p) or ('metadata' in p and (p.get('metadata') or {}).get('type')!='post')
                or (category(p['text'])!=kind and not (expected_anecdote_text is not None
                    and category(p['text'])=='ANECDOTE' and p['text'].strip()==expected_anecdote_text.strip()))):
            raise RuntimeError('Format ou mode de publication modifié avant édition')
    elif same_day or len(posts)>=10:
        raise RuntimeError('Créneau occupé ou file pleine avant création')
    return True
