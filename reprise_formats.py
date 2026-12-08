"""Reprise des mutations annexes depuis la file complète, sans aucune mutation distante.

Une réponse API persistée suivie d'une relecture exacte prouve la programmation,
pas la diffusion Instagram. Un média vidéo différent ne suffit pas sans réponse
confirmée. L'absence passée ne prouve jamais l'échec ni la suppression.
"""
from collections import Counter
import datetime as dt
from pathlib import Path
from calendrier_editorial import parse_due,validate_slot
from audit_coherence import live_kind

def recover_record(kind,record,posts,now,*,video_sources=None):
    state=record.get('etat')
    if state not in ('EN_COURS','ANNULATION_EN_COURS'):return None
    due=parse_due(record['due'])
    day=dt.date.fromisoformat(record['date'])
    if day!=due.date():raise ValueError('Date du journal incohérente')
    validate_slot(kind,record['due'],check_margin=False)
    if due<=now:
        return {'etat':'EXPIRE_INCERTAIN','reprise_utc':now.isoformat(),
                'raison_reprise':'Echeance passée sans confirmation suffisante'}
    if state=='ANNULATION_EN_COURS':
        if kind!='STORY':raise ValueError('Annulation non autorisée')
        # Never infer a successful deletion from absence alone.
        return None
    pid=record.get('mutation_id_confirme')
    if not isinstance(pid,str) or not pid:return None
    expected=record.get('mutation_id_attendu')
    if expected and expected!=pid:raise ValueError('Identifiants contradictoires')
    previous=record.get('previous') or {}
    if previous and previous.get('id_buffer')!=pid:raise ValueError('Révision incohérente')
    if kind=='REEL' and record.get('id_buffer')!=pid:raise ValueError('Identifiant Réel incohérent')
    same=[p for p in posts if parse_due(p['dueAt']).date()==day and
          (live_kind(p)=='STORY')==(kind=='STORY')]
    if len(same)!=1:return None
    p=same[0]
    meta=(p.get('metadata') or {}).get('type')
    if (p.get('id')!=pid or p.get('status')!='scheduled' or p.get('schedulingType')!='automatic'
        or live_kind(p)!=kind or parse_due(p['dueAt'])!=due
        or meta not in {'STORY':('story',),'ACTUS':('post',),'REEL':('reel','reels')}[kind]):return None
    text=record['text'].strip()
    if not text or p['text'].strip()!=text and not(kind=='STORY' and not p['text']):return None
    result={'etat':'PROGRAMME','id_buffer':pid,'confirmation_utc':now.isoformat(),
            'reprise_utc':now.isoformat(),'action_reprise':'CONFIRMATION_API_ET_FILE'}
    if kind=='REEL':
        before=record.get('sources_avant')
        if not isinstance(before,list) or video_sources is None:return None
        after=video_sources(pid)
        if not isinstance(after,list) or len(after)!=1 or after==before or not isinstance(after[0],str) or not after[0]:return None
        result['source_buffer']=after[0]
    return result

def reconcile_formats(root,posts,now,*,video_sources=None,read,write):
    root=Path(root);counts=Counter()
    for directory,kind in (('stories_state','STORY'),('actus_state','ACTUS'),('reels_state','REEL')):
        for path in sorted((root/directory).glob('*.json')):
            try:
                rec=read(path)
                if not isinstance(rec,dict):raise ValueError('Journal illisible')
                if rec.get('etat') not in ('EN_COURS','ANNULATION_EN_COURS'):continue
                if rec.get('date')!=path.stem:raise ValueError('Nom du journal incohérent')
                change=recover_record(kind,rec,posts,now,video_sources=video_sources)
                if not change:counts[kind+'_EN_ATTENTE']+=1;continue
                rec.update(change);write(path,rec)
                counts[kind+'_'+change['etat']]+=1
            except (OSError,ValueError,TypeError,KeyError,AttributeError):counts[kind+'_INVALIDE']+=1
            except Exception:
                # Read failure on a Reel's assets does not prevent other formats.
                counts[kind+'_LECTURE_DIFFEREE']+=1
    return dict(counts)
