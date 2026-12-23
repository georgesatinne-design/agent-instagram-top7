"""Mémoire bornée de recherche iconographique, sans secrets ni données d'accès.
Les résultats positifs servent de pistes et sont toujours revalidés."""
import datetime as dt,json,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]/'actus_state'/'recherche_memoire.json'
def now():return dt.datetime.now(dt.timezone.utc)
def emplacement(path):
    if path is not None:return Path(path)
    import preparation_privee as prive
    return ROOT.parents[1]/'sorties/actus_9e_art/recherche_memoire.json' if prive.active() else ROOT
def read(path=None):
    path=emplacement(path)
    try:
        obj=json.loads(Path(path).read_text(encoding='utf8'))
        if not isinstance(obj,dict):return {}
        return {k:v for k,v in obj.items() if isinstance(v,dict) and isinstance(v.get('date'),str)
                and type(v.get('ok')) is bool and isinstance(v.get('data'),dict if k.startswith('image:') else list)}
    except (OSError,ValueError):return {}
def key(value):return hashlib.sha256(value.encode()).hexdigest()
def get(kind,value,*,path=None):
    row=read(path).get(kind+':'+key(value),{})
    try:
        age=(now()-dt.datetime.fromisoformat(row['date'])).total_seconds()
        ttl=86400 if row.get('ok') else 1800
        if 0<=age<ttl:return row
    except (ValueError,TypeError,KeyError):pass
    return None
def put(kind,value,ok,data,*,path=None):
    path=emplacement(path);rows=read(path)
    rows[kind+':'+key(value)]={'date':now().isoformat(),'ok':bool(ok),'data':data}
    rows=dict(sorted(rows.items(),key=lambda x:x[1].get('date',''),reverse=True)[:350])
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf8');tmp.replace(path)
