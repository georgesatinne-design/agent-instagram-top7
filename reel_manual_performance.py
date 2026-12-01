"""Annexes B.5 à B.7: données réelles uniquement, aucune estimation des Insights."""
import json,math,statistics
from pathlib import Path
from reel_manual import policy,need
def ratios(row):
    def div(a,b):
        x=row.get(a);y=row.get(b)
        if type(x) not in (int,float) or type(y) not in (int,float) or not math.isfinite(x) or not math.isfinite(y) or x<0 or y<=0:return None
        return round(100*x/y,4)
    return {'watch_relative_pct':div('average_watch_s','duration_s'),'sends_per_reach_pct':div('sends','reach'),'shares_per_reach_pct':div('shares','reach'),'likes_per_reach_pct':div('likes','reach'),'follows_per_reach_pct':div('follows','reach'),'saves_per_reach_pct':div('saves','reach')}
def append_observation(path,row):
    need(all(row.get(k) for k in ('reel_id','publication_id','observed_at','published_at','platform','category','hook_type','montage_version','source')),'Identité/mesure manquante')
    need(row['source'] in ('Instagram Insights','Buffer','Meta API','YouTube Analytics','TikTok Analytics'),'Provenance non reconnue')
    from datetime import datetime
    age=(datetime.fromisoformat(row['observed_at'].replace('Z','+00:00'))-datetime.fromisoformat(row['published_at'].replace('Z','+00:00'))).total_seconds()/3600
    need(age>=0,'Mesure avant publication')
    row={**row,'age_hours':age,'ratios':ratios(row)}
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    records=json.loads(path.read_text()) if path.exists() else []
    need(not any(x['publication_id']==row['publication_id'] and x['observed_at']==row['observed_at'] for x in records),'Mesure dupliquée')
    records.append(row);tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(records,ensure_ascii=False,indent=2));tmp.replace(path)
    return row
def compare(row,others,metric):
    age=row['age_hours'];tol=max(3,age*.1)
    def duration(x):
        v=x.get('duration_s')
        return v if type(v) in (int,float) and math.isfinite(v) and v>0 else None
    target=duration(row)
    peers=[x for x in others if target is not None and duration(x) is not None and x['publication_id']!=row['publication_id'] and x['platform']==row['platform'] and x['category']==row['category'] and abs(x['age_hours']-age)<=tol and abs(duration(x)-target)<=10 and x['ratios'].get(metric) is not None]
    # One observation per peer, nearest comparable age.
    uniq={}
    for x in sorted(peers,key=lambda x:abs(x['age_hours']-age)):uniq.setdefault(x['publication_id'],x)
    vals=[x['ratios'][metric] for x in uniq.values()];med=statistics.median(vals) if vals else None
    val=row['ratios'].get(metric)
    return {'n':len(vals),'median':med,'observed':val,'relative_to_median':val/med if val is not None and med else None,'interpretation':'observation, aucune causalité ni garantie'}
def experiment(variable,reference,test,indicator):
    need(variable in policy()['performance']['experiment_variables'],'Variable inconnue')
    need(reference!=test,'Variantes identiques')
    return {'variable':variable,'reference':reference,'test':test,'indicator':indicator,'ages_hours':policy()['performance']['hours'],'minimum_per_arm':policy()['performance']['minimum_comparable_per_arm'],'status':'COLLECTE','results':None,'decision':None}
