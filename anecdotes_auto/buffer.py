"""Buffer GraphQL: lecture réelle des créneaux, création idempotente, priorité des tops.
Ne supprime que NOS publications anecdote et uniquement si un top occupe la journée.
"""
from __future__ import annotations
import datetime as dt,os,time
from urllib.parse import quote,urlparse
import requests
from reseau_illyadera import graphql_request
from PIL import Image
from media_integrite import verify_pages

ENDPOINT='https://api.buffer.com'
ORG_QUERY='query Organizations { account { organizations { id } } }'
DAY_QUERY='''query Posts($organizationId: OrganizationId!, $channelId: ChannelId!, $slotStart: DateTime!, $slotEnd: DateTime!) {
  posts(first: 40, input: {organizationId: $organizationId, filter: { status: [scheduled], channelIds: [$channelId], dueAt: {start: $slotStart, end: $slotEnd}}}) {
    pageInfo { hasNextPage }
    edges { node { id text dueAt status channelId schedulingType metadata { ... on InstagramPostMetadata { type } } } }
  }
}'''
CREATE='''mutation CreatePost($input: CreatePostInput!) {createPost(input:$input) {
 __typename ... on PostActionSuccess { post { id dueAt status } } ... on MutationError {message}
}}'''
EDIT='''mutation EditExistingPost($input: EditPostInput!) {editPost(input:$input) {
 __typename ... on PostActionSuccess { post {id dueAt status} } ... on MutationError {message}
}}'''
DELETE='''mutation DeletePost($input: DeletePostInput!) {deletePost(input:$input) {
 __typename ... on DeletePostSuccess {id} ... on VoidMutationError {message}
}}'''

class BufferError(RuntimeError):pass

def utc(t):return t.astimezone(dt.timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z')
def parse(s):
    value=dt.datetime.fromisoformat(str(s).replace('Z','+00:00'))
    if value.tzinfo is None or value.utcoffset() is None:raise ValueError('Date Buffer sans fuseau')
    return value.astimezone(dt.timezone.utc)

def graphql(query,variables=None,*,post=requests.post,api_key=None):
    api_key=api_key or os.getenv('BUFFER_API_KEY','')
    if not api_key:raise BufferError('BUFFER_API_KEY absent')
    response=graphql_request(post,ENDPOINT,query=query,json={'query':query,'variables':variables or {}},
                  headers={'Content-Type':'application/json','Authorization':'Bearer '+api_key},timeout=35)
    if getattr(response,'status_code',200)==429:
        delay=response.headers.get('Retry-After','inconnu')
        raise BufferError('Limite API Buffer atteinte (429), réessayer après '+str(delay)+' secondes; vérifier la file avant toute nouvelle mutation')
    response.raise_for_status();data=response.json()
    if not isinstance(data,dict):raise BufferError('GraphQL réponse illisible')
    if data.get('errors'):
        raise BufferError('GraphQL erreur: '+str(data['errors']).replace(api_key,'[CLE]')[:400])
    if not isinstance(data.get('data'),dict):raise BufferError('GraphQL sans data')
    return data['data']

class Buffer:
    def __init__(self,*,api_key=None,channel_id=None,organization_id=None,post=requests.post,get=requests.get):
        self.api_key=api_key or os.getenv('BUFFER_API_KEY','')
        self.channel_id=channel_id or os.getenv('BUFFER_CHANNEL_ID','')
        self.organization_id=organization_id or os.getenv('BUFFER_ORGANIZATION_ID','')
        self.post=post;self.get=get
        if not self.channel_id:raise BufferError('BUFFER_CHANNEL_ID absent')
    def call(self,query,variables=None):return graphql(query,variables,post=self.post,api_key=self.api_key)
    def organization(self):
        if self.organization_id:return self.organization_id
        orgs=((self.call(ORG_QUERY).get('account') or {}).get('organizations') or [])
        ids=[str(x['id']) for x in orgs if isinstance(x,dict) and x.get('id')]
        if len(ids)!=1:raise BufferError('Choisir BUFFER_ORGANIZATION_ID (organisation ambiguë)')
        self.organization_id=ids[0];return ids[0]
    def list_scheduled(self):
        """Lit toute la file du canal en une ou plusieurs pages GraphQL.

        À utiliser UNE FOIS par exécution plutôt qu'une requête par jour.
        Échoue si la pagination n'est pas complètement parcourue.
        """
        query="""query ScheduledQueue($organizationId: OrganizationId!, $channelId: ChannelId!, $cursor: String) {
          posts(first: 80, after: $cursor, input: {
            organizationId: $organizationId,
            filter: {status: [scheduled], channelIds: [$channelId]}
          }) {
            pageInfo {hasNextPage endCursor}
            edges {node {id text dueAt status channelId schedulingType metadata { ... on InstagramPostMetadata { type } }}}
          }
        }"""
        items=[];cursor=None;seen={};cursors=set()
        for _ in range(15):
            result=self.call(query,{'organizationId':self.organization(),
                                    'channelId':self.channel_id,'cursor':cursor}).get('posts')
            if not isinstance(result,dict) or not isinstance(result.get('edges'),list):
                raise BufferError('Liste Buffer illisible : aucune publication autorisée')
            for edge in result['edges']:
                node=(edge or {}).get('node') or {}
                if not all(node.get(k) for k in ('id','dueAt','status','channelId')) or not isinstance(node.get('text'),str):
                    raise BufferError('Publication Buffer incomplète : aucune création autorisée')
                if node['status']!='scheduled' or node['channelId']!=self.channel_id:continue
                parse(node['dueAt'])
                node={**node,'metadata':node.get('metadata'),'schedulingType':node.get('schedulingType')}
                if node['id'] in seen:
                    if seen[node['id']]!=node:raise BufferError('Publication changeante pendant la lecture')
                else:
                    items.append(node);seen[node['id']]=node
            page=result.get('pageInfo') or {}
            if page.get('hasNextPage') is False:
                return sorted(items,key=lambda p:parse(p['dueAt']))
            if page.get('hasNextPage') is not True or not page.get('endCursor') or page['endCursor'] in cursors:
                raise BufferError('Pagination Buffer incohérente : aucune création autorisée')
            cursor=page['endCursor'];cursors.add(cursor)
        raise BufferError('La pagination Buffer dépasse la limite de sécurité')

    def day(self,day):
        """Un jour entier Europe/Paris, pas une proximité de 90 secondes."""
        from zoneinfo import ZoneInfo
        p=ZoneInfo('Europe/Paris')
        start=dt.datetime.combine(day,dt.time.min,tzinfo=p)
        end=dt.datetime.combine(day+dt.timedelta(days=1),dt.time.min,tzinfo=p)
        ans=self.call(DAY_QUERY,{'organizationId':self.organization(),'channelId':self.channel_id,
                                  'slotStart':utc(start),'slotEnd':utc(end)}).get('posts')
        if not isinstance(ans,dict) or not isinstance(ans.get('edges'),list) or (ans.get('pageInfo') or {}).get('hasNextPage') is not False:
            raise BufferError('Page de la Queue Buffer incomplète: aucun envoi')
        out=[]
        for edge in ans['edges']:
            node=(edge or {}).get('node') or {}
            if not all(node.get(k) for k in ('id','dueAt','channelId','status')) or not isinstance(node.get('text'),str):
                raise BufferError('Une publication Buffer est illisible')
            node={**node,'metadata':node.get('metadata'),'schedulingType':node.get('schedulingType')}
            if node['channelId']==self.channel_id and node['status']=='scheduled' and not is_story(node):
                if not start<=parse(node['dueAt'])<end:raise BufferError('Publication hors du jour demandé')
                out.append(node)
        return out
    def verify_images(self,base_url,names,folder):
        p=urlparse(base_url)
        if p.scheme!='https' or p.hostname!='raw.githubusercontent.com' or not base_url.endswith('/'):
            raise BufferError('Images GitHub publiques HTTPS requises')
        try:verify_pages(folder,names,count=5)
        except (ValueError,OSError) as exc:raise BufferError('Carrousel anecdote invalide') from exc
        assets=[]
        for name in names:
            url=base_url+quote(name);ok=False
            for k in range(6):
                try:
                    r=self.get(url,timeout=15,stream=True)
                    try:
                        r.raise_for_status();ok=r.headers.get('Content-Type','').lower().startswith('image/')
                    finally:r.close()
                except requests.RequestException:pass
                if ok:break
                if k<5:time.sleep(8)
            if not ok:raise BufferError('Média inaccessible: '+url)
            assets.append({'image':{'url':url}})
        return assets
    def create(self,caption,due_at,assets):
        if not is_anecdote({'text':caption}) or len(caption)>2200:raise BufferError('Légende illisible')
        inp={'text':caption,'channelId':self.channel_id,'schedulingType':'automatic',
             'mode':'customScheduled','needsApproval':False,'dueAt':due_at,
             'assets':assets,'metadata':{'instagram':{'type':'post','shouldShareToFeed':True}}}
        ans=(self.call(CREATE,{'input':inp}).get('createPost') or {})
        if ans.get('message'):raise BufferError('Buffer refuse la publication: '+str(ans['message'])[:250])
        post=ans.get('post') or {}
        if not post.get('id') or post.get('status')!='scheduled' or (post.get('dueAt') and parse(post['dueAt'])!=parse(due_at)):
            raise BufferError('Publication non confirmée: vérifier Buffer avant de relancer')
        return post
    def edit_own(self,post_id,caption,due_at,assets):
        """Corrige exactement notre post programmé, sans toucher au créneau ni en créer un autre."""
        if not post_id or not is_anecdote({'text':caption}) or len(assets)!=5:
            raise BufferError('Modification d’anecdote non autorisée')
        payload={'id':post_id,'text':caption,'assets':assets,
                 'metadata':{'instagram':{'type':'post','shouldShareToFeed':True}},
                 'schedulingType':'automatic','mode':'customScheduled','dueAt':due_at}
        ans=(self.call(EDIT,{'input':payload}).get('editPost') or {})
        if ans.get('message'):raise BufferError('Édition refusée : '+str(ans['message'])[:200])
        post=ans.get('post') or {}
        if post.get('id')!=post_id or post.get('status')!='scheduled' or (
           post.get('dueAt') and parse(post['dueAt'])!=parse(due_at)):
            raise BufferError('Modification non confirmée : vérifier la file Buffer')
        return post
    def delete_own(self,post_id):
        ans=self.call(DELETE,{'input':{'id':post_id}}).get('deletePost') or {}
        if ans.get('__typename')!='DeletePostSuccess' or ans.get('id')!=post_id:
            raise BufferError('Suppression non confirmée; contrôler Buffer: '+str(ans)[:120])
        return ans

def is_top(post):
    import re
    t=post.get('text','').strip()
    return bool(re.match(r'^(?:📚\s*)?TOP\s*(?:5|7)\s*(?:BD|MANGA|COMICS)\b',t,re.I))

def is_anecdote(post):return str(post.get('text','')).startswith(('📚 ANECDOTE BD','📚 ANECDOTE DU 9e ART'))


def is_automatic(post):
    """Live reads normalize absent fields to None; legacy offline fixtures omit them."""
    return 'schedulingType' not in post or post['schedulingType']=='automatic'


def is_anecdote_carousel(post):
    """A narrative caption is not proof of a mutable carousel: never a Reel/story.

    Live Buffer reads explicitly include metadata and schedulingType, including
    None for unavailable evidence. Legacy offline fixtures omit these keys.
    """
    meta=post.get('metadata')
    return (is_anecdote(post) and is_automatic(post)
            and ('metadata' not in post or isinstance(meta,dict) and meta.get('type')=='post'))


def is_story(post):
    return (post.get('metadata') or {}).get('type')=='story'
