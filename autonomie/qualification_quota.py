"""Charge accélérée hors ligne, un canal Free, file de dix objets distincte du quota."""
import datetime as dt
from collections import Counter,deque
from pathlib import Path
import tempfile
from .controle import agenda
from .livraison import PAGES
from .quota_buffer import Guichet,Local,Blocage,WINDOWS,LIMITS
from calendrier_editorial import PARIS


def simuler(jours,externe=0):
    debut=dt.datetime(2027,1,1,6,tzinfo=PARIS)
    pics=Counter()
    fenetres={k:deque() for k in WINDOWS}
    agents=Counter()
    reports=Counter()
    ops=Counter()
    with tempfile.TemporaryDirectory() as td:
        root=Path(td)
        store=Local(root/'journal.json')
        store.creer_simulation()
        gate=Guichet(store)
        def tentative(agent,op,key,t,headers=None):
            def reponse():
                agents[agent]+=1
                ops[op]+=1
                for k,window in WINDOWS.items():
                    q=fenetres[k]
                    while q and q[0]<=t-window:q.popleft()
                    q.append(t)
                    pics[k]=max(pics[k],len(q))
                return 200,headers or {},True
            try:return gate.tenter(agent,op,key,reponse,now=t,ttl=30,creneau=key)
            except Blocage as e:
                reports[str(e)]+=1
                return False
        for i in range(jours):
            now=debut+dt.timedelta(days=i)
            if i%7==0:tentative('MARKETING','statistiques',i,int(now.timestamp()))
            # Un Reel occupe le créneau du mercredi, sans doubler le carrousel.
            for agent,due,_,_ in sorted(agenda(root,now,0,0),key=lambda row:row[1]):
                if agent=='ANECDOTE' and due.weekday()==2:continue
                key=due.isoformat()
                t=int(due.timestamp())-3600
                headers={'RateLimit':f'"30d";r={max(0,1000-externe-len(fenetres["30d"])-1)};t=86400'} if externe else {}
                if not tentative(agent,'file','commun',t,headers):continue
                if not tentative('SUPERVISION','file','commun',t):continue
                if i%10==0 and not tentative(agent,'page',key,t):continue
                if not all(tentative(agent,'media',[key,n],t) for n in range(PAGES.get(agent,1))):continue
                if agent=='REEL' and not all(tentative(agent,'controle',[key,n],t+n) for n in range(2)):continue
                if not tentative(agent,'creer',key,t+10):continue
                tentative(agent,'reconcilier',key,t+20)
                tentative('SUPERVISION','reconcilier',key,t+3900)
        return dict(jours=jours,externe=externe,total=sum(agents.values()),agents=dict(agents),
                    operations=dict(ops),pics=dict(pics),marges={k:LIMITS[k]-pics[k]-(externe if k=='30d' else 0)
                    for k in WINDOWS},reports=dict(reports),simulation=True,diffusion=False)

if __name__=='__main__':
    import json
    for j,e in ((30,0),(90,0),(30,550)):
        print(json.dumps(simuler(j,e)),flush=True)
