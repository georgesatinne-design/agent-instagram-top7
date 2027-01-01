"""Unique entrée planifiée. Les clés locales suivent le travail, pas l'identifiant GitHub."""
import datetime as dt
import resource
from contextlib import contextmanager
from urllib.parse import urlparse
import requests
import time

from calendrier_editorial import aware,utc
from .memoire import Memory
from .suivi import debut,cloture,ecrire,load_json
from .veille_cycles import HEURES


@contextmanager
def trafic(phase):
    # Le processus dédié tourne en série. Contrôler aussi les redirections.
    original=requests.adapters.HTTPAdapter.send
    phase.update(requetes=0,erreurs_http=0)
    def compter(adapter,request,*args,**kwargs):
        host=(urlparse(request.url).hostname or '').lower().rstrip('.')
        if any(host==d or host.endswith('.'+d) for d in
               ('buffer.com','bufferapp.com','instagram.com','cdninstagram.com','facebook.com','fbcdn.net')):
            raise requests.RequestException('Destination sociale interdite')
        phase['requetes']+=1
        try:
            response=original(adapter,request,*args,**kwargs)
        except requests.RequestException:
            phase['erreurs_http']+=1
            raise
        if response.status_code>=400:phase['erreurs_http']+=1
        return response
    requests.adapters.HTTPAdapter.send=compter
    try:yield
    finally:requests.adapters.HTTPAdapter.send=original


def fenetre(now):
    local=aware(now)
    for hour in reversed(HEURES):
        start=local.replace(hour=hour,minute=17,second=0,microsecond=0)
        if local>=start:return start
    return (start-dt.timedelta(days=1)).replace(hour=HEURES[-1])


def passage(root,now,phases,controle):
    path=root/'sorties/validation/orchestration.json'
    journal=load_json(path) if path.exists() else {}
    start=fenetre(now)
    key=utc(start)
    row=journal.setdefault(key,dict(phases={},essais=0))
    if row.get('etat')=='TERMINE':
        print('CRENEAU_DEJA_TRAITE')
        return False
    row.update(etat='EN_COURS',essais=row['essais']+1,debut=utc(now),
               retard_s=int(now.timestamp()-start.timestamp()))
    ecrire(path,journal)
    if row['retard_s']>4500:print('::warning::DECLENCHEMENT_TARDIF')
    errors=[]
    for name,run in phases:
        # Relire les preuves à chaque extraction, même après une interruption.
        previous=row['phases'].get(name,{})
        if name!='integrite' and previous.get('etat')=='TERMINE':continue
        phase=dict(etat='EN_COURS',essais=previous.get('essais',0)+1)
        row['phases'][name]=phase
        ecrire(path,journal)
        t=time.monotonic()
        cpu=time.process_time()
        try:
            with trafic(phase):run()
            phase['etat']='TERMINE'
        except (Exception,SystemExit) as exc:
            phase.update(etat='ECHEC',cause=type(exc).__name__)
            errors.append(name)
        finally:
            phase.update(duree_s=round(time.monotonic()-t,3),cpu_s=round(time.process_time()-cpu,3))
            ecrire(path,journal)
        if errors and name=='integrite':break
    controle(bool(errors))
    row.update(etat='ECHEC' if errors else 'TERMINE',rss_kio=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    ecrire(path,journal)
    if errors:raise RuntimeError('Phases en échec '+','.join(errors))
    return True


def executer(root,m):
    from .reprise_privee import reprendre
    from .livraison import superviser
    from .pilote import cycle
    from .validation import cycle as dossiers
    from anecdotes_auto.recherche_images import reinitialiser_quota
    from .controle import reserve
    def restaurer():
        debut(root,m.now)
        reinitialiser_quota(28)
        reprendre(m,depuis=aware(m.now).date()-dt.timedelta(days=2))
    def renouveler():
        stock=reserve(Memory().now)
        if stock['prets']<10+stock['a_remplacer']+stock['expiration_24h']:
            cycle(reserve_only=True)
    def verifier(interrompu):
        suivi=Memory()
        bilan={}
        try:
            bilan=superviser(suivi,root,epreuves=False)
        finally:
            cloture(root,suivi,m.now,bilan,interrompu=interrompu or not bilan)
    return passage(root,m.now,[
        ('integrite',restaurer),
        ('parents_et_stories',lambda:dossiers(Memory(),limit=3,seconds=540)),
        ('reserve',renouveler)],verifier)
