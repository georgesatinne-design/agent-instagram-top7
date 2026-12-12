"""Supervision lecture seule : état par workflow, jamais de relance aveugle."""
import os,datetime as dt
import statistics
from pathlib import Path
import requests
from reseau_illyadera import read_request
EXPECTED={'anecdotes_bd_auto.yml':36,'anecdotes_bd_phototheque.yml':40,'stories_illyadera.yml':30,
          'reels_illyadera.yml':48,'audit_buffer_lecture_seule.yml':18,'manga_top7_collecte.yml':96,
          'hebdomadaire.yml':96,'comics_top7_auto.yml':144,'actus_9e_art.yml':192,
          'audit_manga_sources.yml':96,'marketing_illyadera.yml':192}
MANUAL=('exemple_anecdote_9_decembre.yml','renouvellement_anecdotes.yml','diagnostic_sources_classements.yml','validation.yml')

def _age(run,now):
    return (now-dt.datetime.fromisoformat(run['created_at'].replace('Z','+00:00'))).total_seconds()/3600

def duration_summary(runs):
    durations=[];waiting=[]
    for r in runs:
        if r.get('status')!='completed' or r.get('conclusion')=='cancelled':continue
        try:
            start=dt.datetime.fromisoformat(r['run_started_at'].replace('Z','+00:00'))
            end=dt.datetime.fromisoformat(r['updated_at'].replace('Z','+00:00'))
            created=dt.datetime.fromisoformat(r['created_at'].replace('Z','+00:00'))
            duration=(end-start).total_seconds()
            if duration>=0:durations.append(duration)
            wait=(start-created).total_seconds()
            if wait>=0:waiting.append(wait)
        except (KeyError,ValueError,TypeError,AttributeError):continue
    return {'effectif':len(durations),'duree_mediane_s':round(statistics.median(durations),1) if durations else None,
            'duree_max_s':round(max(durations),1) if durations else None,
            'attente_mediane_s':round(statistics.median(waiting),1) if waiting else None,
            'limite':'Durée observée du run, pas minutes facturées'}

def inspect_runs(runs,limit,now):
    def valid_run(r):
        if not isinstance(r,dict) or not r.get('id'):return False
        try:
            if _age(r,now)<0:return False
            return True
        except (KeyError,ValueError,TypeError,AttributeError):return False
    invalid=sum(not valid_run(r) for r in runs)
    runs=[r for r in runs if valid_run(r)]
    completed=[r for r in runs if r.get('status')=='completed']
    active=[r for r in runs if r.get('status') in ('queued','in_progress','waiting','requested','pending')]
    waiting=[r for r in active if r.get('status') in ('queued','waiting','requested','pending')]
    ages=[]
    for r in waiting:
        try:
            age=_age(r,now)
            if age>=0:ages.append(age)
        except (KeyError,ValueError,TypeError,AttributeError):continue
    result={'enregistrements_invalides':invalid,'en_cours':len(active),'performance':duration_summary(runs),
            'file_attente':len(waiting),'attente_active_max_s':round(max(ages)*3600,1) if ages else None,
            'annulations_recentes':sum(r.get('conclusion')=='cancelled' for r in completed),
            'effectif_termine':len(completed)}
    if not completed:
        return dict(result,etat='AUCUNE_EXECUTION_TERMINEE_VISIBLE',succes_en_retard=limit is not None)
    last=min(completed,key=lambda r:_age(r,now))
    age=_age(last,now)
    success=[r for r in completed if r.get('conclusion')=='success']
    last_ok=min(success,key=lambda r:_age(r,now)) if success else None
    state='OK' if last.get('conclusion')=='success' else 'A_CONTROLER'
    if limit is not None and age>limit:state='RETARD_A_CONTROLER'
    result['succes_en_retard']=bool(limit is not None and (last_ok is None or _age(last_ok,now)>limit))
    result.update(etat=state,resultat=last.get('conclusion'),age_heures=round(age,1),run_id=last['id'],
                  dernier_succes_id=last_ok['id'] if last_ok else None,
                  dernier_succes_age_heures=round(_age(last_ok,now),1) if last_ok else None,
                  echecs_recents=sum(r.get('conclusion') in ('failure','timed_out','action_required') for r in completed))
    return result

def health():
    from protection_instagram import etat
    return dict(_health(),protection_instagram=etat())


def _health():
    repo=os.environ.get('GITHUB_REPOSITORY');token=os.environ.get('GH_TOKEN')
    if not repo or not token:return {'etat':'ACCES_NON_CONFIGURE'}
    now=dt.datetime.now(dt.timezone.utc);report={}
    # Une liste globale de 100 runs masque les agents peu fréquents quand
    # les agents quotidiens se multiplient. Interroger chaque workflow séparément.
    for file,limit in {**EXPECTED,**dict.fromkeys(MANUAL)}.items():
        try:
            url='https://api.github.com/repos/'+repo+'/actions/workflows/'+file+'/runs'
            r=read_request(requests.get,url,params={'per_page':10,**({} if file=='validation.yml' else {'branch':'main'})},headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json'},timeout=(3,8))
            r.raise_for_status();runs=r.json()['workflow_runs']
            if not isinstance(runs,list):raise ValueError('Liste invalide')
            report[file]=inspect_runs(runs,limit,now)
            report[file]['cadence']='MANUEL_OU_EVENEMENT' if limit is None else 'PLANIFIE'
        except (requests.RequestException,ValueError,KeyError,TypeError,AttributeError):
            report[file]={'etat':'ACCES_NON_CONFIRME'}
    from qualite_illyadera import quality_snapshot,repair_advice
    quality=quality_snapshot(Path('.'))
    readable=sum(r['etat']!='ACCES_NON_CONFIRME' for r in report.values())
    return {'etat':'LECTURE_DIRECTE' if readable==len(report) else ('LECTURE_PARTIELLE' if readable else 'ACCES_NON_CONFIRME'),
            'workflows':report,'qualite_editoriale':quality,'corrections_documentaires':repair_advice(quality),'coordination':coordination_health(report),'politique':'Un succès technique ne prouve pas une publication. Pas de relance après mutation incertaine sans réconciliation des reçus. Aucun secret ni log brut conservé.'}

def documentary_health(root, now):
    """Indicateurs locaux sans accès Buffer ni déclenchement de publication."""
    import json
    root=Path(root)
    def load(name):
        try:
            value=json.loads((root/'anecdotes_state'/name).read_text(encoding='utf8'))
            return value if isinstance(value,dict) else {}
        except (OSError,ValueError):
            return {}
    def age(value):
        try:
            delta=(now-dt.datetime.fromisoformat(value.replace('Z','+00:00'))).total_seconds()/3600
            return round(delta,1) if delta>=0 else None
        except (AttributeError,TypeError,ValueError):
            return None
    stock=load('stock_photos_rapport.json')
    collect=load('collecte_rapport.json')
    ready,target=stock.get('prets_en_stock'),stock.get('stock_cible')
    stock_age=age(stock.get('date'))
    collect_age=age(collect.get('controle_date_utc'))
    valid=type(ready) is int and type(target) is int and ready>=0 and target>0
    status='INCONNU' if not valid or stock_age is None else (
        'RAPPORT_ANCIEN' if stock_age>40 else ('RESERVE_INSUFFISANTE' if ready<target else 'OBJECTIF_ATTEINT'))
    direct=collect.get('decouverte_directe')
    structured=collect.get('decouverte_structuree')
    direct=direct if isinstance(direct,dict) else {}
    structured=structured if isinstance(structured,dict) else {}
    return {'phototheque':{'etat':status,'prets':ready if valid else None,
                           'cible':target if valid else None,'age_heures':stock_age},
            'decouverte':{'age_heures':collect_age,
                          'etat':'INCONNU' if collect_age is None else ('RAPPORT_ANCIEN' if collect_age>40 else 'RAPPORT_DISPONIBLE'),
                          'nouveaux_directs':direct.get('nouveaux'),
                          'nouveaux_structures':structured.get('nouveaux'),
                          'index':structured.get('statut')},
            'limite':'Rapports locaux historiques, aucune preuve de diffusion Instagram.'}


def coordination_health(workflows, *, alert_seconds=900):
    """Priorités de contrôle, jamais d'annulation ni de relance automatique."""
    alerts=[]
    for name,report in sorted(workflows.items()):
        if name not in EXPECTED or not isinstance(report,dict):continue
        state=report.get('etat')
        if report.get('enregistrements_invalides'):
            alerts.append({'workflow':name,'motif':'DONNEES_EXECUTION_INVALIDES'})
        if state in ('ACCES_NON_CONFIRME','AUCUNE_EXECUTION_TERMINEE_VISIBLE'):
            alerts.append({'workflow':name,'motif':'VISIBILITE_INSUFFISANTE'})
        elif state=='RETARD_A_CONTROLER' or report.get('succes_en_retard'):
            alerts.append({'workflow':name,'motif':'SUCCES_EN_RETARD'})
        elif state=='A_CONTROLER':
            alerts.append({'workflow':name,'motif':'DERNIERE_EXECUTION_A_CONTROLER'})
        wait=report.get('attente_active_max_s')
        if isinstance(wait,(int,float)) and wait>=alert_seconds:
            alerts.append({'workflow':name,'motif':'ATTENTE_PROLONGEE','secondes':wait})
    return {'alertes':alerts,'seuil_attente_s':alert_seconds,
            'etat':'CONTROLE_REQUIS' if alerts else ('AUCUNE_ALERTE_VISIBLE' if workflows else 'INCONNU'),
            'politique':'Lecture seule : vérifier les reçus et la file avant toute intervention.'}

def ranking_health(root, now):
    """Continuité des créneaux et reçus locaux, jamais preuve de diffusion."""
    from continuite_editoriale import check_slots
    try:
        report=check_slots(root,now)
    except (OSError,ValueError,TypeError,KeyError):
        return {'etat':'CONTROLE_NON_CONFIRME','alertes':[],
                'limite':'Lecture des reçus impossible; aucune relance automatique.'}
    return {**report,'etat':'CONTROLE_REQUIS' if report['alertes'] else 'AUCUNE_ALERTE_VISIBLE'}
