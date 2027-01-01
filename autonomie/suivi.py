"""Journal privé des préparations, distinct des intentions et des reçus."""
import datetime as dt
import json
from calendrier_editorial import aware,utc
from media_integrite import atomic_bytes
from .controle import agenda,reserve
from .validation import digest,load_json
from .livraison import PAGES


def ecrire(path,data):
    atomic_bytes(path,json.dumps(data,ensure_ascii=False,sort_keys=True,indent=2).encode())


def debut(root,now):
    path=root/'sorties/validation/cycles.json'
    journal=load_json(path) if path.exists() else {}
    local=aware(now)
    date=local.date().isoformat()
    jour=journal.setdefault(date,{})
    # Une seule campagne de prospection par date locale, même après interruption.
    collecte=not any(r['collecte'] for r in jour.values())
    ident=utc(now)
    jour[ident]=dict(collecte=collecte,etat='EN_COURS')
    ecrire(path,journal)
    return collecte


def cloture(root,memory,start,report,*,interrompu=False):
    base=root/'sorties/validation'
    journal=load_json(base/'cycles.json')
    day=aware(start).date()
    record=journal[day.isoformat()][utc(start)]
    alerts=set()
    now=memory.now
    stock=reserve(now)
    record['reserve']=stock
    if stock['prets']<10:alerts.add('RESERVE_INSUFFISANTE')
    for kind,due,state,_ in agenda(root,now,past=1,future=8):
        if kind not in PAGES and kind!='STORY':continue
        date=due.date().isoformat()
        folder=base/date
        path=folder/'suivi.json'
        suivi=load_json(path) if path.exists() else {}
        slot=suivi.setdefault(kind,dict(echeance=utc(due),historique=[],diffusion=False))
        action=memory.data['actions'].get('VALIDATION@'+date,{})
        result=report.get(date,{})
        status=action.get('etat','A_PREPARER')
        row=dict(etat=status)
        if state in ('CONFLIT','RECU_LOCAL','REFUS_SPAM_PARENT'):
            row['etat']=state
        elif action.get('incident_reprise'):
            row['etat']='DOSSIER_A_REPARER'
        elif status in ('DOSSIER_VERIFIE','REVUE_REQUISE'):
            try:
                data=load_json(folder/'validation.json')
                if (data!=action['details'] or data['date']!=date or data.get('diffusion') is not False
                        or data['story']['parent_sha256']!=data['empreintes'][0]
                        or digest(folder/'story.png')!=data['story']['story_sha256']):
                    raise ValueError('PREUVE_DIVERGENTE')
                row['empreintes']=[data['story']['story_sha256']] if kind=='STORY' else data['empreintes']
                if data.get('periode_source'):row['periode']=data['periode_source']
                if data.get('periode_a_confirmer') or data.get('glissant'):
                    row['etat']='PERIODE_INVALIDE'
                elif result.get('etat') in ('DOSSIER_INVERIFIABLE','DOSSIER_A_REPARER','ARCHIVE_DATEE'):
                    row['etat']=result['etat']
                elif result.get('etat')=='REVUE_REQUISE':
                    row['etat']='REVUE_REQUISE'
                if action.get('derniere_verification'):
                    row['cause']=action['derniere_verification']['cause']
                    if row['etat']=='DOSSIER_VERIFIE':row['etat']='REVUE_REQUISE'
            except (OSError,ValueError,TypeError,KeyError,IndexError):
                row['etat']='DOSSIER_INVERIFIABLE'
        if action.get('cause'):row['cause']=action['cause']
        if row['etat'] in ('ECHEC','DOSSIER_A_REPARER','DOSSIER_INVERIFIABLE') or row.get('cause') and row.get('empreintes'):
            alerts.add('ECHEC_'+kind)
        left=(due.astimezone(dt.timezone.utc)-now.astimezone(dt.timezone.utc)).total_seconds()
        if left<=11*3600 and row['etat'] not in ('DOSSIER_VERIFIE','RECU_LOCAL','REFUS_SPAM_PARENT'):
            row['alerte']='RETARD' if left<=0 else 'ECHEANCE_PROCHE'
            alerts.add(row['alerte']+'_'+kind)
        if row!=slot.get('dernier'):
            slot['historique'].append(dict(row,controle=utc(now)))
            slot['dernier']=row
            ecrire(path,suivi)
    if interrompu:alerts.add('CYCLE_INTERROMPU')
    record.update(fin=utc(now),etat='INTERROMPU' if interrompu else 'TERMINE',alertes=sorted(alerts))
    ecrire(base/'cycles.json',journal)
    for code in sorted(alerts):print('::warning::'+code,flush=True)
    return alerts
