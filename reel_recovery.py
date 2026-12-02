"""Bounded recovery for local preview stages only. No external mutations.
Persist successful checkpoints with input identity and output hashes. Never
treat a failed validation as success or retry indefinitely.
"""
import hashlib,json,subprocess
from pathlib import Path
from datetime import datetime,timezone

def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()
def identity(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,allow_nan=False).encode()).hexdigest()
def atomic(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf8')
    tmp.replace(path)
def file_record(root,names):
    root=Path(root).resolve();result={}
    for name in names:
        p=(root/name).resolve()
        if not p.is_relative_to(root) or not p.is_file() or p.stat().st_size==0:raise ValueError('Pièce absente : '+name)
        result[name]=sha(p)
    return result
class Recovery:
    def __init__(self,root):
        self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True)
        self.path=self.root/'recovery.json'
        try:self.data=json.loads(self.path.read_text())
        except FileNotFoundError:self.data={'stages':{},'events':[],'publication_allowed':False}
    def event(self,stage,state,**details):
        self.data['events'].append({'stage':stage,'state':state,'at':datetime.now(timezone.utc).isoformat(),**details})
        atomic(self.path,self.data)
    def run(self,stage,inputs,outputs,strategies,*,validate=lambda:None):
        key=identity(inputs);old=self.data['stages'].get(stage,{})
        if old.get('key')==key and old.get('state')=='OK':
            try:
                if file_record(self.root,outputs)==old['files']:
                    validate();self.event(stage,'REPRISE_VERIFIEE');return
            except (ValueError,OSError,RuntimeError,subprocess.SubprocessError):pass
        self.data['stages'][stage]={'key':key,'state':'EN_COURS'}
        failures=[]
        for name,action in strategies:
            self.event(stage,'ESSAI',strategy=name)
            try:
                for output in outputs:
                    dest=(self.root/output).resolve()
                    if not dest.is_relative_to(self.root.resolve()):raise ValueError('Sortie hors dossier')
                    if dest.is_file():dest.unlink()
                action();validate();files=file_record(self.root,outputs)
            except (ValueError,OSError,RuntimeError,subprocess.SubprocessError) as exc:
                failures.append({'strategy':name,'error':str(exc)[:1500]})
                self.event(stage,'ECHEC',**failures[-1]);continue
            self.data['stages'][stage]={'key':key,'state':'OK','files':files,'strategy':name}
            self.event(stage,'OK',strategy=name);return
        self.data['stages'][stage]={'key':key,'state':'BLOQUE','failures':failures}
        self.event(stage,'BLOQUE',reason='Solutions autorisées épuisées')
        raise RuntimeError(stage+' : '+str(failures))
