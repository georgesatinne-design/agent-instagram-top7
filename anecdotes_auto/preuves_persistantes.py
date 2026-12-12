"""Conserve les pistes documentaires entre les cycles, sans les rendre publiables."""
import datetime as dt
import re
from .catalogue import valid_fact, independent_proofs, source_organization

def fresh(f,now):
    try:
        age=now-dt.datetime.fromisoformat(f['controle_date_utc'])
        return bool(re.fullmatch(r"[a-f0-9]{64}",f.get("empreinte_page_sha256",""))) and valid_fact(f) and dt.timedelta(0)<=age<=dt.timedelta(days=30)
    except (ValueError,TypeError,KeyError,AttributeError):return False

def load_pending(raw,now):
    if not isinstance(raw,dict):return {}
    result={}
    for key,rows in list(raw.items())[-250:]:
        if not isinstance(rows,list):continue
        valid=[f for f in rows if isinstance(f,dict) and f.get('id')==key and fresh(f,now)]
        if valid:result[key]=valid[-8:]
    return result

def remember(pending,fact):
    rows=pending.setdefault(fact['id'],[])
    rows[:]=[f for f in rows if f['url_source']!=fact['url_source']]
    rows.append(fact)
    del rows[:-8]

def corroborate(rows,now):
    rows=[f for f in rows if fresh(f,now)]
    if not rows:return None
    a=rows[-1]
    # Deux affirmations et créateurs identiques, pas deux copies de la même page.
    if any((f['fait'],f['contexte'],f['detail'])!=(a['fait'],a['contexte'],a['detail']) for f in rows):return None
    for b in rows[:-1]:
        if source_organization(a['url_source'])==source_organization(b['url_source']):continue
        if a['empreinte_page_sha256']==b['empreinte_page_sha256']:continue
        result={**a,'controle_editorial':'DEUX_SOURCES_INDEPENDANTES',
            'preuves_independantes':[{'url':f['url_source'],'page_sha256':f['empreinte_page_sha256'],
                'assertions_sha256':f['preuve_structuree']['empreinte_assertions'],'date_utc':f['controle_date_utc']} for f in (a,b)]}
        if a['preuve_structuree'].get('mode')=='EVENEMENT':
            for proof,source in zip(result['preuves_independantes'],(a,b)):
                proof['extrait']=source['preuve_structuree']['extrait']
                if 'contexte_bd' in source['preuve_structuree']:
                    proof['contexte_bd']=source['preuve_structuree']['contexte_bd']
        if independent_proofs(result):return result
    return None
