"""Verify actual delivery, independently of creation receipts. No mutation.
Buffer's status sent and sentAt are evidence of delivery reported by Buffer,
not an independent Instagram availability check. Never resubmit a missing post.
"""
import datetime as dt
import json
from pathlib import Path
from collections import Counter,defaultdict
from urllib.parse import urlparse
from anecdotes_auto.buffer import BufferError,parse,utc,is_story
from audit_buffer import category
from historique_editions import edition_key

QUERY="""query RecentDelivery($organizationId: OrganizationId!, $channelId: ChannelId!, $start: DateTime!, $end: DateTime!, $cursor: String) {
 posts(first: 40, after: $cursor, input: {organizationId: $organizationId, filter: {status: [sent,error,sending,scheduled], channelIds: [$channelId], dueAt: {start: $start,end: $end}}}) {
 pageInfo {hasNextPage endCursor}
 edges {node {id text dueAt status sentAt externalLink channelId schedulingType metadata {... on InstagramPostMetadata {type}}}}
 }
}"""

def recent(buffer,start,end):
    seen={};cursors=set();cursor=None
    for _ in range(10):
        page=buffer.call(QUERY,{'organizationId':buffer.organization(),'channelId':buffer.channel_id,'start':utc(start),'end':utc(end),'cursor':cursor}).get('posts')
        if not isinstance(page,dict) or not isinstance(page.get('edges'),list):raise BufferError('Historique de diffusion incomplet')
        for edge in page['edges']:
            p=(edge or {}).get('node') or {}
            if not isinstance(p.get('id'),str) or not p['id'] or p.get('channelId')!=buffer.channel_id or p.get('status') not in ('sent','error','sending','scheduled') or not isinstance(p.get('text'),str):raise BufferError('Historique de diffusion invalide')
            due=parse(p['dueAt'])
            if not start<=due<=end:raise BufferError('Historique hors intervalle demandé')
            if p['id'] in seen and seen[p['id']]!=p:raise BufferError('Historique modifié pendant la pagination')
            seen[p['id']]=p
        info=page.get('pageInfo') or {}
        if info.get('hasNextPage') is False:return list(seen.values())
        cursor=info.get('endCursor')
        if info.get('hasNextPage') is not True or not cursor or cursor in cursors:raise BufferError('Pagination historique invalide')
        cursors.add(cursor)
    raise BufferError('Historique trop volumineux')

def receipts(root):
    root=Path(root)
    def read(path):
        value=json.loads(path.read_text(encoding='utf8'))
        if not isinstance(value,dict):raise ValueError('Reçu illisible')
        return value
    for directory in ('buffer_receipts','manga_buffer_receipts','comics_buffer_receipts'):
        for path in (root/directory).glob('*.json'):
            try:
                r=read(path)
                if r.get('statut')!='POST_PROGRAMME':continue
                kind,_=edition_key(r.get('edition',path.stem))
                yield kind,r['id_buffer'],parse(r['date_programmee_utc']),r.get('texte_public')
            except (OSError,ValueError,TypeError,KeyError):yield 'RECU_INVALIDE',None,None,None
    path=root/'anecdotes_state'/'programmes.json'
    if path.exists():
        for r in read(path).values():
            if isinstance(r,dict) and r.get('etat')=='PROGRAMME':
                try:yield 'ANECDOTE',r['id_buffer'],parse(r['due_at']),r.get('texte_public')
                except (ValueError,TypeError,KeyError):yield 'RECU_INVALIDE',None,None,None
    for directory,kind in [('stories_state','STORY'),('reels_state','REEL'),('actus_state','ACTUS')]:
        for path in (root/directory).glob('*.json'):
            try:
                r=read(path)
                if r.get('etat')=='PROGRAMME':yield kind,r['id_buffer'],parse(r['due']),r.get('text')
            except (OSError,ValueError,TypeError,KeyError):yield 'RECU_INVALIDE',None,None,None

def evaluate(expected,posts,start,end,now):
    byid=defaultdict(list);counts=defaultdict(Counter)
    for post in posts:byid[post['id']].append(post)
    seen=set()
    for kind,pid,due,text in expected:
        if kind=='RECU_INVALIDE':counts[kind]['invalide']+=1;continue
        if not start<=due<=end:continue
        identity=(kind,pid,due)
        if identity in seen:continue
        seen.add(identity);tally=counts[kind]
        candidates=byid.get(pid,[])
        if not candidates:tally['ABSENT_NON_CONFIRME']+=1;continue
        if len(candidates)!=1:tally['AMBIGU']+=1;continue
        p=candidates[0]
        typ=(p.get('metadata') or {}).get('type')
        expected_type=is_story(p) if kind=='STORY' else (typ in ('reel','reels') if kind=='REEL' else not is_story(p) and category(p['text'])==kind)
        if not expected_type or parse(p['dueAt'])!=due or (text is not None and p['text'].strip()!=str(text).strip() and not(kind=='STORY' and not p['text'])):
            tally['DIVERGENCE']+=1;continue
        if p['status']=='error':tally['ERREUR_DIFFUSION']+=1;continue
        if p['status']!='sent':
            tally['EN_COURS' if due+dt.timedelta(hours=2)>now else 'RETARD_DIFFUSION']+=1;continue
        try:
            sent=parse(p['sentAt'])
            if sent>now+dt.timedelta(minutes=5) or sent<due-dt.timedelta(minutes=15):raise ValueError('Date incohérente')
        except (ValueError,TypeError,KeyError):tally['ENVOI_SANS_DATE_CONFIRMEE']+=1;continue
        if p.get('schedulingType')!='automatic':tally['ENVOI_NON_AUTOMATIQUE']+=1;continue
        url=urlparse(p.get('externalLink') or '')
        if url.scheme=='https' and url.hostname in ('instagram.com','www.instagram.com') and not url.username and not url.password and url.path.strip('/'):
            tally['ENVOYE_BUFFER_LIEN_INSTAGRAM']+=1
        else:tally['ENVOYE_BUFFER_SANS_LIEN']+=1
    alerts=sum(n for c in counts.values() for k,n in c.items() if k not in ('EN_COURS','ENVOYE_BUFFER_LIEN_INSTAGRAM','ENVOYE_BUFFER_SANS_LIEN'))
    return {'etat':'ECARTS_DIFFUSION' if alerts else ('CONTROLE_SANS_ECART' if seen else 'AUCUN_RECU_RECENT'),'par_format':{k:dict(v) for k,v in sorted(counts.items())},'recus_controles':len(seen),'alertes':alerts,'limite':'Statut sent et lien rapportés par Buffer; aucun accès direct Instagram, aucun renvoi.'}

def audit(root,buffer,now):
    start=now-dt.timedelta(days=7);end=now-dt.timedelta(hours=2)
    return evaluate(receipts(root),recent(buffer,start,end),start,end,now)
