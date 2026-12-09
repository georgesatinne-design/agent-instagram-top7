"""Supervision autonome des déclenchements réels, sans appeler Buffer.

Une exécution GitHub réussie ne prouve ni la création ni la diffusion.
Les preuves de diffusion proviennent uniquement du dernier audit Buffer.
"""
import datetime as dt
import json
import os
from pathlib import Path
from urllib.parse import urlencode
import requests

AGENTS={
    'hebdomadaire':7,'manga_top7_collecte':3,'comics_top7_auto':3,
    'actus_9e_art':8,'anecdotes_bd_auto':2,'anecdotes_bd_phototheque':2,
    'reels_illyadera':2,'stories_illyadera':2,'audit_buffer_lecture_seule':2,
    'marketing_illyadera':8,'audit_manga_sources':5,
}
def stamp(value):
    return dt.datetime.fromisoformat(value.replace('Z','+00:00'))

def classify(rows,now,days):
    rows=[r for r in rows if r.get('conclusion')!='skipped' and r.get('created_at')]
    rows.sort(key=lambda r:r['created_at'],reverse=True)
    if not rows:return {'etat':'AUCUNE_EXECUTION_OBSERVEE','publication_confirmee':False}
    recent=rows[0];age=now-stamp(recent['created_at'])
    result={'date':recent['created_at'],'url':recent.get('html_url'),'conclusion':recent.get('conclusion'),
            'publication_confirmee':False}
    if age>dt.timedelta(days=days):result['etat']='DECLENCHEMENT_TROP_ANCIEN'
    elif recent.get('status')!='completed':result['etat']='EN_COURS'
    elif recent.get('conclusion')=='success':result['etat']='EXECUTION_REUSSIE_NON_PREUVE_DIFFUSION'
    else:result['etat']='INCIDENT_EXECUTION'
    return result

def run(root,*,session=None,now=None):
    if session is None:
        with requests.Session() as s:return run(root,session=s,now=now)
    now=now or dt.datetime.now(dt.timezone.utc)
    repo=os.environ['GITHUB_REPOSITORY']
    if repo!='georgesatinne-design/agent-instagram-top7':raise RuntimeError('Dépôt non autorisé')
    token=os.environ['GITHUB_TOKEN'];base='https://api.github.com/repos/'+repo
    headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28'}
    def get(path,params=None):
        response=session.get(base+path,params=params,headers=headers,timeout=15,allow_redirects=False)
        response.raise_for_status()
        return response.json()
    since=(now-dt.timedelta(days=9)).date().isoformat()
    query={'branch':'main','event':'schedule','created':'>='+since,'per_page':100}
    observed={k:[] for k in AGENTS}
    # Old direct routes remain visible after migration. Ignore all skipped jobs.
    for agent in AGENTS:
        rows=get('/actions/workflows/'+agent+'.yml/runs',{**query,'per_page':10}).get('workflow_runs',[])
        for row in rows:
            if row.get('status')=='completed':
                jobs=get('/actions/runs/'+str(row['id'])+'/jobs',{'per_page':100}).get('jobs',[])
                if not any(j.get('conclusion')!='skipped' for j in jobs):continue
            observed[agent].append(row)
            break
    # The central scheduler is authoritative once deployed. One central run
    # contains many skipped routes; look at child jobs, not the parent result.
    for page in range(1,4):
        rows=get('/actions/workflows/illyadera_orchestration.yml/runs',{**query,'page':page}).get('workflow_runs',[])
        for row in rows:
            jobs=get('/actions/runs/'+str(row['id'])+'/jobs',{'per_page':100}).get('jobs',[])
            for j in jobs:
                agent=str(j.get('name','')).split(' / ',1)[0].strip()
                if agent not in observed or j.get('conclusion')=='skipped':continue
                observed[agent].append({**row,'status':j.get('status'),'conclusion':j.get('conclusion')})
        if len(rows)<100:break
        # All routes have recent evidence; do not spend the API budget needlessly.
        if all(observed.values()):break
    from anecdotes_auto.stock_images import stock_snapshot
    root=Path(root)
    path=root/'marketing_state/coherence_buffer.json'
    try:buffer=json.loads(path.read_text(encoding='utf8'))
    except (OSError,ValueError):buffer={}
    return {'date_utc':now.isoformat(),'agents':{k:classify(v,now,AGENTS[k]) for k,v in observed.items()},
        'reserve':stock_snapshot(state=root/'anecdotes_state',now=now),
        'buffer':{'etat':buffer.get('etat','NON_OBSERVE'),'date_utc':buffer.get('date_utc'),
                  'diffusion':buffer.get('diffusion',{'etat':'ACCES_NON_CONFIRME'})},
        'note':'Aucune mutation Buffer. Un job réussi ne prouve pas une publication.'}
if __name__=='__main__':
    report=run(Path('.'))
    out=Path('sorties/autonomie_illyadera.json');out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(report,ensure_ascii=False,indent=2))
    if any(v['etat'] in ('AUCUNE_EXECUTION_OBSERVEE','DECLENCHEMENT_TROP_ANCIEN','INCIDENT_EXECUTION') for v in report['agents'].values()):
        raise SystemExit(2)
