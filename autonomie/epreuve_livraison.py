"""Épreuve locale isolée du transport et des reçus réels. Aucune entrée réseau."""
from __future__ import annotations

import datetime as dt
import json
import tempfile
from pathlib import Path
from anecdotes_auto.buffer import Buffer, CREATE
from calendrier_editorial import parse_due, validate_slot, utc
from protection_instagram import analyser_reponse, controle_creneau, consigner, lire, SUSPENSIONS
from .livraison import (CANAL, ORIGINE, confirmer, contrat, digest, edition,
                        identite, load_json, sauver, rapprocher_intention)
from .reprise import verify_assets


class FileFictive:
    channel_id=CANAL
    def __init__(self,incident=''):
        self.incident=incident
        self.posts=[]
        self.appels=0

    def organization(self):
        return 'organisation-simulation'

    def call(self,query,variables):
        if not hasattr(self,'gate'):raise RuntimeError('Journal de simulation obligatoire')
        creation=query==CREATE
        body=variables['input'] if creation else variables
        op='creer' if creation else 'page' if variables.get('after') else 'reconcilier' if self.appels else 'file'
        return self.gate.tenter(self.agent,op,body,lambda:(200,{},self.repondre(query,variables)),
            creneau=[self.channel_id,body.get('dueAt')],now=self.timestamp)

    def repondre(self,query,variables):
        if query==CREATE:
            self.appels+=1
            body=variables['input']
            if body['channelId']!=CANAL or not all(a['image']['url'].startswith(ORIGINE) for a in body['assets']):
                raise ValueError('Transport d’essai obligatoire')
            failures={'spam':'Instagram flagged this post as potential spam.',
                      'restriction':'Your Instagram account is temporarily restricted',
                      'media':'Unsupported format'}
            if self.incident in failures:
                return {'createPost':{'message':failures[self.incident]}}
            if self.incident=='temporaire':return {}
            post=dict(id='simulation-'+identite(body)[:20],text=body['text'],status='scheduled',
                      dueAt=body['dueAt'],channelId=CANAL,metadata={'type':'post'},
                      assets=[dict(source=a['image']['url'],mimeType='image/png') for a in body['assets']])
            self.posts.append(post)
            if self.incident=='coupure':raise ConnectionError('Réponse perdue après création')
            if self.incident=='ambigu':return {'createPost':{'post':{'id':post['id']}}}
            receipt={k:post[k] for k in ('id','dueAt','status')}
            if self.incident=='heure':receipt['dueAt']='2000-01-01T00:00:00Z'
            if self.incident=='permutation':post['assets'].reverse()
            return {'createPost':{'post':receipt}}
        if 'ScheduledQueue' not in query and 'RecoverMedia' not in query:
            raise ValueError('Requête inattendue')
        return {'posts':{'pageInfo':{'hasNextPage':self.incident=='pagination'},
                         'edges':[{'node':post} for post in self.posts if post['status']=='scheduled']}}


def eprouver(version,files,queue,store,now,*,operations=(),quota=None):
    """Tester le contrat de transport après les contrôles métier, sans lever le verrou réel."""
    if type(queue) is not FileFictive:raise ValueError('File fictive obligatoire')
    body=contrat(version)
    due=parse_due(body['dueAt'])
    validate_slot(version['module'],due,now=now)
    if [digest(file) for file in files]!=version['pages']:raise ValueError('Pages modifiées')
    urls=[a['image']['url'] for a in body['assets']]
    journal=store/'incidents-simulation.json'
    key=body['channelId']+'|'+body['dueAt']
    intent=store/(identite(key)+'.json')
    if any(row['cause'] in SUSPENSIONS for row in lire(journal)):return 'SUSPENSION'
    if intent.exists():return 'RECONCILIATION_SEULE'
    from .quota_buffer import Guichet,Local
    compteur=Local(store/'simulation-quota.json')
    if not hasattr(queue,'gate') and not compteur.path.exists() and not list(store.glob('*.json')):
        try:compteur.creer_simulation()
        except FileExistsError:pass
    queue.gate=Guichet(compteur)
    queue.timestamp=int(now.timestamp())
    queue.agent=version['module']
    try:scheduled=Buffer.list_scheduled(queue)
    except (RuntimeError,ValueError,TypeError):return 'FILE_INCOMPLETE'
    if len(scheduled)>=10:return 'FILE_PLEINE'
    if any(parse_due(p['dueAt']).date()==due.date() and p['metadata']['type']=='post' for p in scheduled):
        return 'DOUBLON_CRENEAU'
    if any(p['text']==body['text'] for p in scheduled):return 'DOUBLON_TEXTE'
    reasons=controle_creneau(due,now,None if operations is None else list(operations)+
                             [parse_due(p['dueAt']) for p in scheduled],quota=quota)
    if reasons:return reasons[0]
    # Réservation exclusive avant la mutation, même en cas d'interruption immédiate.
    rec=dict(simulation=True,etat='INTENTION',empreinte=identite(body),renvoi=False)
    try:
        with intent.open('x') as out:json.dump(rec,out)
    except FileExistsError:return 'RECONCILIATION_SEULE'
    try:
        data=queue.call(CREATE,{'input':body})
        cause=analyser_reponse(503 if queue.incident=='temporaire' else 200,{'data':data})
        if cause=='RECU_BUFFER':
            receipt=data['createPost']['post']
            if parse_due(receipt['dueAt'])!=due:raise ValueError('Créneau différent')
            rec.update(id=receipt['id'],etat='RECU_A_VERIFIER')
            sauver(intent,rec)
            rows=Buffer.list_scheduled(queue)
            expected=dict(id=receipt['id'],text=body['text'],dueAt=body['dueAt'])
            verify_assets(queue,expected,urls,'post')
            cause=confirmer(body,receipt['id'],rows,now)
    except OSError:cause='CONNEXION'
    except (KeyError,ValueError,RuntimeError,TypeError):cause='AMBIGU'
    if cause!='FILE_CONFIRMEE':consigner(cause if cause in ('SPAM','RESTRICTION','MEDIA','QUOTA',
                    'TEMPORAIRE','CONNEXION','REFUS','AUTHENTIFICATION') else 'AMBIGU',key,path=journal)
    rec['etat']=cause
    sauver(intent,rec)
    return cause


def simulation(version,files,incident=''):
    """Temps virtuel et quota fictif, jamais injectés dans le prévol réel."""
    queue=FileFictive(incident)
    payload=contrat(version)
    due=parse_due(payload['dueAt'])
    now=due-dt.timedelta(hours=3)
    quota=dict(quota_total=100,quota_usage=0,quota_duration=86400)
    with tempfile.TemporaryDirectory() as temp:
        path=Path(temp)
        result=eprouver(version,files,queue,path,now,quota=quota)
        replay=eprouver(version,files,queue,path,now,quota=quota)
        output=dict(simulation=True,programmation=result,reprise=replay,mutations_fictives=queue.appels)
        if result in ('CONNEXION','AMBIGU','TEMPORAIRE','FILE_CONFIRMEE'):
            intent=path/(identite(CANAL+'|'+payload['dueAt'])+'.json')
            rec=load_json(intent)
            state,ident=rapprocher_intention(payload,rec,Buffer.list_scheduled(queue),now)
            output['rapprochement']=state
            if ident and result in ('CONNEXION','AMBIGU'):
                rec.update(id=ident,etat=state)
                sauver(intent,rec)
        if result!='FILE_CONFIRMEE':return output
        post=queue.posts[0]
        later=due+dt.timedelta(hours=1)
        output['retard']=confirmer(payload,post['id'],queue.posts,later)
        post.update(status='sent',externalId='media-simulation')
        output['envoi']=confirmer(payload,post['id'],queue.posts,later)
        output['publication']='PUBLICATION_SIMULEE' if output['envoi']=='ENVOI_BUFFER_SEUL' else 'NON_VERIFIEE'
        output['verification_proprietaire']='NON_EFFECTUEE'
        return output


def auditer(root):
    """Rejouer les dossiers sans aucune écriture dans leurs journaux de publication."""
    import preparation_privee as prive
    if not prive.active() or root!=prive.ROOT:raise RuntimeError('Atelier isolé requis')
    for file in sorted((root/'sorties/validation').glob('*/validation.json')):
        version,files,reasons=edition(root,load_json(file))
        print(version['date'],version['module'],len(files),reasons,simulation(version,files),native(version,files))


def native(version,files):
    """Octets réels locaux et réponses intégralement fictives, sans client HTTP."""
    from .quota_buffer import Local,Guichet
    with tempfile.TemporaryDirectory() as td:
        store=Local(Path(td)/'quota.json')
        store.creer_simulation()
        return _native(version,files,Guichet(store))


def _native(version,files,gate):
    def operation(op,key,fn):
        return gate.tenter(version['module'],op,key,lambda:(200,{},fn()),creneau=version['date'])
    from .medias_buffer import fichier,reception,mutation,suivi,rapprocher,accuser
    org,canal='organisation-test','canal-test'
    receipts=[]
    for i,(path,h) in enumerate(zip(files,version['pages'],strict=True)):
        req=fichier(path,h,org)
        receipts.append(operation("media",h,lambda:reception(201,dict(id=f'page-{i}',type='image',mimeType='image/png',
                         status='ready',image=dict(width=1080,height=1350),size=len(req.body)),req)))
    payload=json.loads(mutation(version,canal,receipts).body)['variables']['input']
    due=parse_due(payload['dueAt'])
    journal=operation("creer",payload,lambda:accuser(payload,200,dict(data=dict(createPost=dict(
        __typename='PostActionSuccess',post=dict(id='test',status='scheduled',dueAt=payload['dueAt']))))))
    if journal.get('id')!='test':raise ValueError('SIMULATION_RECU_INVALIDE')
    post=dict(id='test',channelId=canal,dueAt=payload['dueAt'],text=payload['text'],
              status='scheduled',metadata=dict(type='post'),
              assets=[dict(id=r['id'],mimeType='image/png',status='ready') for r in receipts])
    pages=[(suivi(org,canal,due),200,dict(data=dict(posts=dict(pageInfo=dict(hasNextPage=False),
                                                        edges=[dict(node=post)]))))]
    before=operation('reconcilier','avant',lambda:rapprocher(payload,journal,org,pages,due-dt.timedelta(hours=1)))
    post.update(status='sent',sentAt=payload['dueAt'])
    after=operation('reconcilier','apres',lambda:rapprocher(payload,journal,org,pages,due))
    return dict(simulation=True,diffusion=False,pages=len(files),file=before,statut_buffer=after)


if __name__=='__main__':
    import preparation_privee as prive
    prive.ouvrir()
    auditer(prive.ROOT)
