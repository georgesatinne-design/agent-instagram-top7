"""Expérience prospective Reels: montage A (respiration) / B (cadence).
Aucun changement des faits, des créneaux, des sources ou des visuels choisis.
Mesures réelles, rapprochement exact des reçus, même fenêtre de maturité.
"""
import datetime as dt,json,math,statistics
from pathlib import Path
from zoneinfo import ZoneInfo
START=dt.date(2026,12,2)
MIN_ARM=6
def assignment(day):
    if isinstance(day,str):day=dt.date.fromisoformat(day)
    return 'A' if ((day-START).days//7)%2==0 else 'B'
def select_profile(day,root):
    day=dt.date.fromisoformat(day) if isinstance(day,str) else day
    try:
        p=json.loads((Path(root)/'marketing_state'/'strategie.json').read_text(encoding='utf8'))
        age=(day-dt.date.fromisoformat(p['date'])).days
        r=p.get('experience_reels',{})
        if 0<=age<=14 and r.get('version')=='V9_1' and r.get('etat')=='SIGNAL_CONFIRME' and r.get('choix') in ('A','B'):
            # Une semaine sur quatre reste une exploration; le signal n'est pas causal.
            return assignment(day) if ((day-START).days//7)%4==3 else r['choix']
    except (OSError,ValueError,TypeError,KeyError,AttributeError):pass
    return assignment(day)
def sample(posts,root,now,previous=()):
    from marketing_illyadera import classify,metrics,key
    received={}
    for path in (Path(root)/'reels_state').glob('*.json'):
        try:
            r=json.loads(path.read_text(encoding='utf8'))
            if r.get('etat')=='PROGRAMME' and r.get('version')=='REEL_FR_MOTION_STUDIO_V9_1' and r.get('montage',{}).get('profile') in ('A','B'):
                received[r['id_buffer']]=r
        except (OSError,ValueError,KeyError,TypeError,AttributeError):continue
    rows={}
    for row in previous if isinstance(previous,(list,tuple)) else ():
        if not isinstance(row,dict) or row.get('version')!='V9_1' or row.get('profile') not in ('A','B'):continue
        if not isinstance(row.get('edition'),str) or not row['edition']:continue
        values=[row.get('partages_par_portee'),row.get('visionnage_normalise',0)]
        if all(type(x) in (int,float) and 0<=x<math.inf for x in values):
            rows.setdefault(row['edition'],row)
    for post in posts:
        if not isinstance(post,dict) or not isinstance(post.get('id'),str):continue
        r=received.get(post['id'])
        if not r or classify(post)!='REEL':continue
        try:
            date=dt.datetime.fromisoformat(post['dueAt'].replace('Z','+00:00'))
            due=dt.datetime.fromisoformat(r['due'].replace('Z','+00:00'))
            if date!=due or post.get('text','').strip()!=r['text'].strip():continue
            age=(now-date).total_seconds()/86400
            if not 7<=age<=14:continue
            m=metrics(post);reach=m.get('reach',0)
            if reach<=0 or 'share' not in m:continue
            row={'version':'V9_1','edition':r['date'],'profile':r['montage']['profile'],'age_jours':round(age,2),'partages_par_portee':m['share']/reach}
            from reel_retention import watch_seconds
            watch=watch_seconds(post)
            if watch is not None and float(r.get('duration',0))>0:row['visionnage_normalise']=watch/float(r['duration'])
            # Un seul relevé par vidéo, le premier à maturité comparable.
            rows.setdefault(row['edition'],row)
        except (ValueError,TypeError,KeyError,ZeroDivisionError,AttributeError):continue
    return sorted(rows.values(),key=lambda x:x['edition'])[-48:]
def evaluate(rows):
    arms={a:[r for r in rows if r.get('profile')==a] for a in ('A','B')}
    n={a:len(v) for a,v in arms.items()}
    result={'version':'V9_1','etat':'COLLECTE','choix':None,'effectifs':n,'fenetre_jours':[7,14],'indicateur':'partages_par_portee','observations':rows,'limite':'Comparaison observationnelle, pas de causalité démontrée.'}
    if min(n.values())<MIN_ARM:return result
    med={a:statistics.median(r['partages_par_portee'] for r in v) for a,v in arms.items()}
    result['medianes']=med
    best=max(med,key=med.get);other='B' if best=='A' else 'A'
    # Confirmation sur deux moitiés chronologiques et garde-fou de visionnage disponible.
    halves={}
    for a,v in arms.items():
        v=sorted(v,key=lambda x:x['edition']);mid=len(v)//2
        halves[a]=[statistics.median(r['partages_par_portee'] for r in h) for h in (v[:mid],v[mid:])]
    result['medianes_par_moitie']=halves
    watch={a:[r['visionnage_normalise'] for r in v if 'visionnage_normalise' in r] for a,v in arms.items()}
    compatible=True
    if min(map(len,watch.values()))>=MIN_ARM:
        wm={a:statistics.median(v) for a,v in watch.items()}
        result['medianes_visionnage_normalise']=wm;compatible=wm[best]>=.85*wm[other]
    if med[best]-med[other]>=.005 and med[best]>=1.3*med[other] and all(x>y for x,y in zip(halves[best],halves[other])) and compatible:
        result.update(etat='SIGNAL_CONFIRME',choix=best)
    else:result['etat']='SIGNAL_INSUFFISANT'
    return result
