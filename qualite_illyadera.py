"""Indicateurs communs, issus des reçus et preuves réelles, jamais des seuls runs."""
import json
from pathlib import Path
from collections import Counter
def read(path):
    try:return json.loads(path.read_text(encoding='utf8'))
    except (OSError,ValueError):return None
def rows_of(value):
    return [x for x in value if isinstance(x,dict)] if isinstance(value,list) else []

def news_quality(record):
    proofs=rows_of(record.get('preuves_images'))
    valid=[p for p in proofs if isinstance(p.get('image_url'),str) and p['image_url'] and isinstance(p.get('sha256'),str) and p['sha256'] and p.get('etat')!='SANS_VISUEL']
    unique=len({p['sha256'] for p in valid})
    subjects=rows_of(record.get('sujets'))
    return {'sujets':len(subjects),'visuels_valides':len(valid),'visuels_distincts':unique,
            'sources':len({s.get('source') for s in subjects if isinstance(s.get('source'),str) and s['source']}),
            'redaction_tracee':sum(bool(s.get('redaction')) for s in subjects),
            'da':record.get('design_version'),'etat':'COMPLET' if len(subjects)==len(valid)==unique==5 else 'A_CORRIGER'}
def quality_snapshot(root):
    root=Path(root);result={}
    rows=[]
    for p in sorted((root/'actus_state').glob('[0-9][0-9][0-9][0-9]-??-??.json'))[-8:]:
        rec=read(p)
        if isinstance(rec,dict):rows.append({'edition':p.stem,**news_quality(rec)})
    result['ACTUS']=rows
    for kind,folder in [('BD','buffer_receipts'),('MANGA','manga_buffer_receipts'),('COMICS','comics_buffer_receipts')]:
        entries=[]
        for p in sorted((root/folder).glob('*.json'))[-8:]:
            r=read(p)
            if isinstance(r,dict):entries.append({'edition':p.stem,'statut':r.get('statut'),'pages':r.get('pages'),'preuve_image':'NON_MESUREE'})
        result[kind]=entries
    photos=[]
    for p in sorted((root/'anecdotes_state'/'preuves_photos').glob('*.json'),key=lambda x:x.stat().st_mtime)[-12:]:
        r=read(p)
        if not isinstance(r,dict):continue
        records=rows_of(r.get('photos'))
        hashes={x.get('sha256') for x in records if isinstance(x.get('sha256'),str) and x['sha256'] and x.get('pertinence')}
        photos.append({'anecdote':p.stem,'visuels_distincts':len(hashes),'etat':'COMPLET' if len(hashes)>=3 else 'A_CORRIGER'})
    result['ANECDOTES']=photos
    return result
def repair_advice(snapshot):
    # Les agents reprennent uniquement la phase documentaire. Aucun renvoi aveugle.
    tasks=[]
    for kind,rows in snapshot.items():
        for row in rows[-1:]:
            if row.get('etat')=='A_CORRIGER':
                tasks.append({'agent':kind,'action':'RECHERCHE_DOCUMENTAIRE_ET_MEDIA','reference':row.get('edition') or row.get('anecdote'),
                              'mutation_buffer':False})
    return tasks
