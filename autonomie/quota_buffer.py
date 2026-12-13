"""Guichet de simulation uniquement. Aucune primitive HTTP, aucune clé Buffer."""
from __future__ import annotations
from collections.abc import Mapping
import base64, fcntl, hashlib, json, os, re, subprocess, time
from pathlib import Path
from media_integrite import atomic_bytes
from reseau_illyadera import retry_at

WINDOWS={'15m':900,'24h':86400,'30d':2592000}
LIMITS={'15m':150,'24h':600,'30d':1000}
AGENTS={'BD':90,'MANGA':90,'COMICS_HEBDO':85,'ACTUS':85,'ANECDOTE':185,
        'STORY':180,'REEL':85,'MARKETING':12,'SUPERVISION':90}
OPERATIONS={'file':160,'page':45,'media':310,'controle':90,'creer':80,
            'reconcilier':180,'statistiques':12,'sonde':5}
OPTIONAL={'statistiques','page'}
ESSENTIAL={'reconcilier','sonde'}
def signature(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()

class Blocage(RuntimeError):pass

def initial():
    return dict(schema=1,simulation=True,journal=[],intentions={},suspension=0,
                encours=None,limites={},cache={},dernier=0,incident=None)

def encoder(data):
    return json.dumps(dict(data=data,sha256=signature(data)),ensure_ascii=False).encode()

def decoder(raw):
    try:
        box=json.loads(raw)
        data=box['data']
        if box['sha256']!=signature(data) or data.keys()!=initial().keys() or data['schema']!=1 or data['simulation'] is not True:
            raise ValueError()
        if not isinstance(data['journal'],list) or not all(isinstance(data[k],dict) for k in ('cache','limites','intentions')):raise ValueError()
        last=0
        for t,a,o,k,status in data['journal']:
            if not last<=t<=data['dernier'] or a not in AGENTS or o not in OPERATIONS or len(k)!=64:raise ValueError()
            last=t
        return data
    except (ValueError,TypeError,KeyError,AttributeError) as e:raise Blocage('COMPTEUR_INVALIDE') from e

class Local:
    """Tests multi-processus, jamais un substitut à un état partagé entre runners."""
    def __init__(self,path):self.path=Path(path)
    def creer_simulation(self):
        with self.path.open('xb') as f:f.write(encoder(initial()))
    def lire(self):
        try:raw=self.path.read_bytes()
        except OSError as e:raise Blocage('COMPTEUR_ABSENT') from e
        return decoder(raw),hashlib.sha256(raw).digest()
    def publier(self,data,version):
        with self.path.with_suffix('.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            if self.lire()[1]!=version:raise Blocage('CONCURRENCE')
            atomic_bytes(self.path,encoder(data))

class Partage:
    """CAS GitHub Contents. Branche de qualification dédiée, sans initialisation implicite."""
    url='repos/georgesatinne-design/illyadera-atelier-prive/contents/qualification/quota.json'
    branche='qualification/quota-simulation'
    def lire(self):
        obj=json.loads(subprocess.check_output(['gh','api',self.url+'?ref='+self.branche]))
        return decoder(base64.b64decode(obj['content'])),obj['sha']
    def publier(self,data,version):
        content=base64.b64encode(encoder(data)).decode()
        body=dict(branch=self.branche,sha=version,content=content,message='Journal de simulation hors diffusion')
        subprocess.run(['gh','api','-X','PUT',self.url,'--input','-'],input=json.dumps(body).encode(),
                       stdout=subprocess.DEVNULL,check=True)

def limites(data,headers,now):
    for name in ('ratelimit-policy','ratelimit'):
        for entry in headers.get(name,'').split(','):
            if not entry.strip():continue
            key=entry.split(';')[0].strip(' "')
            values=dict(re.findall(r';\s*([qwrt])\s*=\s*(\d+)(?=\s*(?:;|$))',entry))
            if key not in WINDOWS:raise ValueError()
            window=WINDOWS[key]
            if name=='ratelimit-policy':
                if int(values['w'])!=window:raise ValueError()
                value=int(values['q'])
                ttl=window
                field='q'
            else:
                value=int(values['r'])
                ttl=max(1,int(values['t']))
                field='r'
            row=data['limites'].setdefault(key,{})
            previous,expiry=row.get(field,(value,0))
            row[field]=[min(value,previous) if expiry>now else value,max(expiry,now+ttl)]

class Guichet:
    def __init__(self,store,*,limits=None,reserve=100,seuils=(600,800),agents=None,operations=None):
        self.store=store
        self.limits={k:min(v,(limits or {}).get(k,v)) for k,v in LIMITS.items()}
        self.reserve=max(100,reserve)
        self.seuils=seuils
        self.agents={**AGENTS,**(agents or {})}
        self.operations={**OPERATIONS,**(operations or {})}

    def tenter(self,agent,operation,cle,reponse,*,now=None,ttl=0,creneau=None):
        """Une réservation durable précède chaque réponse fictive. Échec de commit = gel."""
        t=int(time.time() if now is None else now)
        d,v=self.store.lire()
        if t<d['dernier'] or d['encours']:raise Blocage('INTERRUPTION_OU_HORLOGE')
        if agent not in self.agents or operation not in self.operations:raise Blocage('INCONNU')
        if d['suspension']>t or (d['incident'] and operation!='sonde'):raise Blocage('SUSPENSION')
        k=signature([operation,cle])
        if operation=='creer':
            if not creneau or signature(creneau) in d['intentions']:raise Blocage('CRENEAU_OCCUPE')
            if k in d['intentions'].values():raise Blocage('DOUBLON')
        if operation=='file' and ttl>0 and k in d['cache']:
            stamp,cached=d['cache'][k]
            if 0<=t-stamp<min(ttl,60):return cached
        rows=d['journal']=[r for r in d['journal'] if t-r[0]<WINDOWS['30d']]
        for key,window in WINDOWS.items():
            n=sum(t-r[0]<window for r in rows)
            bounds=d['limites'].get(key,{})
            limit=self.limits[key]
            q,until=bounds.get('q',[limit,0])
            if until>t:limit=min(q,limit)
            left,until=bounds.get('r',[limit,0])
            restant=min(limit-n,left if until>t else limit)
            if restant<=(self.reserve if key=='30d' else 0):raise Blocage('LIMITE_'+key)
        usage=max(len(rows),self.limits['30d']-restant)
        if usage>=self.seuils[1] and operation not in ESSENTIAL:raise Blocage('CRITIQUE')
        if usage>=self.seuils[0] and operation in OPTIONAL:raise Blocage('ECONOMIE')
        if sum(r[1]==agent for r in rows)>=self.agents[agent]:raise Blocage('BUDGET_AGENT')
        if sum(r[2]==operation for r in rows)>=self.operations[operation]:raise Blocage('BUDGET_OPERATION')
        if d['incident'] and d['incident']!='429':raise Blocage('REVUE_REQUISE')
        if operation=='creer':
            d['intentions'][signature(creneau)]=k
            d['cache'].clear()
        for row in d['limites'].values():
            if 'r' in row:row['r'][0]=max(0,row['r'][0]-1)
        ticket=os.urandom(16).hex()
        d.update(dernier=t,encours=ticket)
        rows.append([t,agent,operation,k,'RESERVE'])
        self.store.publier(d,v)
        # Relecture obligatoire, y compris si un stockage renvoie un succès trompeur.
        d,v=self.store.lire()
        if d['encours']!=ticket:raise Blocage('RESERVATION_ABSENTE')
        try:
            status,headers,value=reponse()
            if not isinstance(headers,Mapping):headers={}
            if type(status)!=int and status!='SPAM':status=0
            headers={str(a).lower():str(b) for a,b in headers.items()}
        except Exception:
            d['journal'][-1][-1]='REPONSE_PERDUE'
            d['encours']=None
            self.store.publier(d,v)
            raise
        d['journal'][-1][-1]=status
        d['encours']=None
        if status==429:
            d.update(incident='429',suspension=retry_at(headers.get('retry-after'),t) or t+86400)
        elif status in (401,403) or status=='SPAM':
            d['incident']='REVUE_REQUISE'
        elif operation=='sonde' and d['incident']:
            if status==200:d.update(incident=None,suspension=t+3600)
            else:d['suspension']=t+86400
        try:limites(d,headers,t)
        except (ValueError,KeyError):d['incident']='ENTETES_INVALIDES'
        if operation=='file' and status==200 and ttl:
            d['cache']={k:[t,value]}
        self.store.publier(d,v)
        return value
