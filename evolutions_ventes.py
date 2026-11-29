"""Variations du rang de ventes général, indépendantes du classement manga.
Un Top 200 intégral permet de constater une entrée, pas d'inventer un volume.
"""
import datetime as dt
from urllib.parse import urlparse
from manga_sources_hebdo import get_html,parse_top200,pub_date,_period_for_article,EvidenceError
from manga_score_publication import ean_valide
import requests

def full_ranks(rows):
    if not isinstance(rows,list) or len(rows)!=200:return None
    if not all(isinstance(r,dict) and ean_valide(r.get('ean')) and type(r.get('rang')) is int for r in rows):return None
    if sorted(r['rang'] for r in rows)!=list(range(1,201)) or len({r['ean'] for r in rows})!=200:return None
    return {r['ean']:r['rang'] for r in rows}

def general_movements(data,previous,*,getter=get_html):
    data['variations_generales_completes']=False
    for b in data['titres']:
        b['mouvement_general']='NON DOCUMENTÉ'
        b.pop('rang_general_precedent',None)
    if not previous or data.get('source')!=previous.get('source') or not data.get('source'):return
    try:
        start=dt.date.fromisoformat(data['debut_ventes'])
        end=dt.date.fromisoformat(previous['fin_ventes'])
        prior_start=dt.date.fromisoformat(previous['debut_ventes'])
        if start!=end+dt.timedelta(days=1) or (end-prior_start).days!=6:return
    except (KeyError,ValueError,TypeError):return
    complete=full_ranks(previous.get('rangs_generaux'))
    partial={b['ean']:b['rang_general_livres'] for b in previous.get('titres',[]) if ean_valide(b.get('ean')) and type(b.get('rang_general_livres')) is int and 1<=b['rang_general_livres']<=200}
    if complete is None:
        url=previous.get('url_source','')
        u=urlparse(url)
        if u.scheme=='https' and u.hostname in ('actualitte.com','www.actualitte.com') and not u.username and not u.password and '/article/' in u.path:
            try:
                html=getter(url)
                a,z=_period_for_article(html,pub_date(html))
                if (a,z)!=(prior_start.isoformat(),end.isoformat()):raise EvidenceError('Période historique différente')
                rows=[{'ean':b['ean'],'rang':b['rang_general']} for b in parse_top200(html)]
                candidate=full_ranks(rows)
                if candidate is not None and all(candidate.get(e)==rank for e,rank in partial.items()):
                    complete=candidate
                    previous['rangs_generaux']=rows
            except (requests.RequestException,ValueError,TypeError,KeyError):pass
    ranks=complete if complete is not None else partial
    data['variations_generales_completes']=complete is not None
    for b in data['titres']:
        ean=b.get('ean');rank=b.get('rang_general_livres')
        if not ean_valide(ean) or type(rank) is not int or not 1<=rank<=200:continue
        if ean in ranks:
            old=ranks[ean];delta=old-rank
            b['rang_general_precedent']=old
            b['mouvement_general']=f'+{delta} PL.' if delta>0 else f'−{-delta} PL.' if delta<0 else 'STABLE'
        elif complete is not None:b['mouvement_general']='ENTRÉE TOP 200'
