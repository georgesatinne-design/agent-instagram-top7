"""Contrats Buffer et Meta. Préparation hors ligne sans secret ni transport HTTP."""
from base64 import b64encode
from hashlib import sha256
from io import BytesIO
import re
from datetime import timedelta
from urllib.parse import urlparse
from PIL import Image
from requests import Request
from calendrier_editorial import parse_due,utc
from protection_instagram import classer
from anecdotes_auto.buffer import CREATE

UPLOAD='https://uploads.buffer.com/uploads'
API='https://api.buffer.com'
IDENT=re.compile(r'[A-Za-z0-9_-]{1,128}')
# Lien externe de Buffer et permalien Meta doivent désigner le même carrousel.
SUIVI="""query Livraison($organizationId: OrganizationId!, $channelId: ChannelId!, $cursor: String, $start: DateTime!, $end: DateTime!) {
 posts(first: 80, after: $cursor, input: {organizationId: $organizationId,
 filter: {dueAt: {start: $start, end: $end}, channelIds: [$channelId], status: [scheduled, sending, sent, error, needs_approval]}}) {
 pageInfo {hasNextPage endCursor}
 edges {node {id channelId status dueAt sentAt text externalLink error {message}
 assets {id mimeType status} metadata {... on InstagramPostMetadata {type}}}}
 }}"""


def ident(value):
    if not isinstance(value,str) or not IDENT.fullmatch(value):raise ValueError('Identifiant invalide')
    return value


def fichier(page,empreinte,organisation):
    """tus en un seul bloc. Nom neutre, aucun chemin ou original dans les métadonnées."""
    if page.is_symlink() or page.suffix!='.png' or page.stat().st_size>8_000_000:
        raise ValueError('Page finale attendue')
    raw=page.read_bytes()
    if sha256(raw).hexdigest()!=empreinte:raise ValueError('Empreinte de page divergente')
    with Image.open(BytesIO(raw)) as im:
        if im.format!='PNG' or im.size!=(1080,1350) or im.is_animated:raise ValueError('Format invalide')
        im.verify()
    encode=lambda s:b64encode(s.encode()).decode('ascii')
    headers={'Tus-Resumable':'1.0.0','Content-Type':'application/offset+octet-stream',
             'Upload-Length':str(len(raw)),
             'Upload-Metadata':'filename '+encode(empreinte+'.png')+',organizationId '+encode(ident(organisation))}
    return Request('POST',UPLOAD,headers=headers,data=raw).prepare()


def reception(code,body,requete):
    if code!=201 or not isinstance(body,dict):
        raise ValueError(classer(code,body.get('message','') if isinstance(body,dict) else ''))
    if body.get('status')!='ready':raise ValueError('MEDIA_NON_PRET')
    if body.get('mimeType')!='image/png' or body.get('type')!='image':raise ValueError('MEDIA')
    if body.get('size')!=len(requete.body):raise ValueError('MEDIA_TRONQUE')
    image=body.get('image')
    if (not isinstance(image,dict) or (image.get('width'),image.get('height'))!=(1080,1350)):
        raise ValueError('MEDIA_DIMENSIONS')
    return dict(id=ident(body.get('id')),sha256=sha256(requete.body).hexdigest())


def mutation(version,canal,receipts):
    """Réutiliser le contrat du coordinateur, remplacer chaque URL par un ID Buffer."""
    from .livraison import contrat
    payload=contrat(version)
    if [r['sha256'] for r in receipts]!=version['pages']:raise ValueError('Ordre des médias divergent')
    ids=[ident(r['id']) for r in receipts]
    if len(set(ids))!=len(ids):raise ValueError('Média en double')
    payload.update(channelId=ident(canal),assets=[{'image':{'id':i}} for i in ids])
    return Request('POST',API,json={'query':CREATE,'variables':{'input':payload}}).prepare()


def suivi(org,canal,echeance,curseur=None):
    due=parse_due(echeance)
    return Request('POST',API,json={'query':SUIVI,'variables':{
        'organizationId':ident(org),'channelId':ident(canal),'cursor':curseur,
        'start':utc(due-timedelta(hours=24)),'end':utc(due+timedelta(hours=24))}}).prepare()


def lecture_meta(compte,curseur=None):
    if not re.fullmatch(r'[0-9]{1,32}',compte):raise ValueError('Compte Meta invalide')
    params={'fields':'id,caption,media_type,timestamp,permalink,children{id,media_type}','limit':25}
    if curseur:params['after']=curseur
    return Request('GET',f'https://graph.facebook.com/v23.0/{compte}/media',params=params).prepare()


def code_post(url):
    if not isinstance(url,str):return None
    try:p=urlparse(url)
    except ValueError:return None
    if p.scheme!='https' or p.netloc not in ('instagram.com','www.instagram.com'):return None
    match=re.fullmatch(r'/(?:[A-Za-z0-9_.]+/)?p/([a-zA-Z0-9_-]+)/?',p.path)
    return match[1] if match else None


def verifier_meta(payload,post,compte,pages,now):
    """pages associe chaque réponse Graph à la requête préparée qui l'a produite."""
    from .livraison import confirmer
    state=confirmer(payload,post.get('id'),[post],now)
    if state!='ENVOI_BUFFER_SEUL':return state
    code=code_post(post.get('externalLink'))
    if not code:return 'LIEN_INSTAGRAM_ABSENT'
    cursor=None
    seen=set()
    for request,body in pages:
        if (request.method!='GET' or request.url!=lecture_meta(compte,cursor).url
            or not isinstance(body,dict) or body.get('error') or not isinstance(body.get('data'),list)):
            return 'LECTURE_META_INVERIFIABLE'
        found=[x for x in body['data'] if isinstance(x,dict) and code_post(x.get('permalink'))==code]
        if len(found)>1:return 'AMBIGU'
        if found:
            item=found[0]
            children=item.get('children') or {}
            rows=children.get('data') if isinstance(children,dict) else None
            if (not item.get('id') or not isinstance(rows,list) or (children.get('paging') or {}).get('next')
                or any(not isinstance(x,dict) or not x.get('id') or x.get('media_type')!='IMAGE' for x in rows)
                or len({x['id'] for x in rows})!=len(rows)):return 'INVERIFIABLE'
            if post.get('externalId') and post['externalId']!=item['id']:return 'DISCORDANCE'
            if item.get('media_type')!='CAROUSEL_ALBUM' or item.get('caption')!=payload['text']:return 'DISCORDANCE'
            try:
                due=parse_due(payload['dueAt'])
                sent=parse_due(post['sentAt'])
                published=parse_due(item['timestamp'])
            except (KeyError,ValueError,TypeError,AttributeError):return 'INVERIFIABLE'
            if not (due<=sent<=now and due<=published<=now and len(rows)==len(payload['assets'])):
                return 'DISCORDANCE'
            return 'PUBLICATION_CONFIRMEE'
        paging=body.get('paging') or {}
        if not paging.get('next'):return 'MEDIA_NON_OBSERVE'
        cursor=(paging.get('cursors') or {}).get('after')
        if not cursor or cursor in seen:return 'LECTURE_META_INVERIFIABLE'
        seen.add(cursor)
    return 'LECTURE_META_INCOMPLETE'


def rapprocher(payload,registre,organisation,pages,now,compte,lectures=()):
    """Réconcilier même sans reçu. Une lecture partielle ne permet jamais de réémettre."""
    from .livraison import rapprocher_intention
    if registre.get('etat') in ('SPAM','RESTRICTION','REFUS','MEDIA','AUTHENTIFICATION'):
        return registre['etat']
    cursor=None
    seen=set()
    posts=[]
    for req,code,body in pages:
        expected=suivi(organisation,payload['channelId'],payload['dueAt'],cursor)
        if req.url!=expected.url or req.method!='POST' or req.body!=expected.body:
            return 'LECTURE_INCOHERENTE'
        if code!=200 or not isinstance(body,dict) or body.get('errors'):
            return classer(code,body.get('errors','') if isinstance(body,dict) else '')
        try:
            result=body['data']['posts']
            info=result['pageInfo']
            posts.extend(edge['node'] for edge in result['edges'])
            if info['hasNextPage'] is False:break
            if info['hasNextPage'] is not True:return 'FILE_INCOMPLETE'
            cursor=info['endCursor']
            if not isinstance(cursor,str) or not cursor or cursor in seen:return 'FILE_INCOMPLETE'
            seen.add(cursor)
        except (KeyError,TypeError):return 'FILE_INCOMPLETE'
    else:return 'FILE_INCOMPLETE'
    state,key=rapprocher_intention(payload,registre,posts,now)
    if state!='ENVOI_BUFFER_SEUL' or not lectures:return state
    return verifier_meta(payload,next(p for p in posts if p['id']==key),compte,lectures,now)


def accuser(payload,code,body,*,erreur=None):
    """Un reçu fixe l'identifiant à relire. Aucun retour n'autorise une répétition."""
    from protection_instagram import analyser_reponse
    from .livraison import identite
    state=classer(code,erreur=erreur) if erreur else analyser_reponse(code,body)
    trace=dict(empreinte=identite(payload),etat=state,renvoi=False)
    if state=='RECU_BUFFER':
        try:
            row=body['data']['createPost']
            post=row['post']
            if row['__typename']!='PostActionSuccess' or parse_due(post['dueAt'])!=parse_due(payload['dueAt']):
                raise ValueError()
            trace['id']=ident(post['id'])
        except (KeyError,ValueError,TypeError,AttributeError):
            trace['etat']='AMBIGU'
    return trace
