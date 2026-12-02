"""Restore only integrity-checked prior local preview checkpoints.
The current Recovery stage rechecks inputs, code and validation before reuse.
"""
from pathlib import Path
from shutil import copy2
import json
from reel_recovery import file_record,atomic,Recovery

def restore_verified(source,dest,allowed):
    source=Path(source).resolve();dest=Path(dest).resolve()
    if source==dest or not (source/'recovery.json').is_file():return []
    prior=json.loads((source/'recovery.json').read_text())
    local=Recovery(dest);restored=[]
    for name,row in prior.get('stages',{}).items():
        if name not in allowed or row.get('state')!='OK' or not row.get('files'):continue
        try:
            if file_record(source,list(row['files']))!=row['files']:continue
            for rel in row['files']:
                p=(dest/rel).resolve()
                if not p.is_relative_to(dest):raise ValueError('Sortie hors dossier')
                p.parent.mkdir(parents=True,exist_ok=True)
                copy2(source/rel,p)
            if file_record(dest,list(row['files']))!=row['files']:continue
            local.data['stages'][name]=row
            local.event(name,'CHECKPOINT_IMPORTÉ_A_REVALIDER')
            restored.append(name)
        except (ValueError,OSError):continue
    return restored
