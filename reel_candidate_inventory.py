"""Pont en lecture seule entre banque/photothèque et laboratoire Reels.
Un stock de carrousel prêt ne prouve pas une narration ni les droits d'un Reel.
"""
import argparse
import json
from pathlib import Path
from anecdotes_auto.catalogue import bank, read, STATE, valid_fact, fingerprint
from anecdotes_auto.politique_editoriale import accepte
from anecdotes_auto.stock_reutilisable import restore

def inventory(facts, stock, programmes, state, *, restore_fn=restore):
    held={v.get('fact_id') for v in programmes.values() if v.get('etat') in ('PROGRAMME','EN_COURS','EN_ATTENTE')}
    rows=[]
    for f in facts:
        fid=f['id'];record=stock.get(fid,{})
        row={'fact_id':fid,'fingerprint':fingerprint(f),'source':f['url_source'],'fact':f['fait'],
             'context':f['contexte'],'detail':f['detail'],'documented_hook':f['hook'],
             'publication_allowed':False,'status':'A_RECHERCHER','assets':[]}
        if not accepte(f) or not valid_fact(f):
            row['status']='REJETE_EDITORIAL'
        elif fid in held:
            row['status']='DEJA_RESERVE_OU_HISTORIQUE'
        else:
            result=restore_fn(f,state,record)
            if result:
                paths,proofs=result
                compatible=[(p,x) for p,x in zip(paths,proofs)
                            if x.get('illustration_IA') is False and x.get('licence','').lower().startswith(('domaine public','public domain','cc0'))]
                row['assets']=[{'file':str(p.relative_to(Path(state).resolve())),'sha256':x['sha256'],'notice':x['url_commons'],
                                'licence':x['licence'],'pertinence':x['pertinence']} for p,x in compatible]
                row['status']='A_ANNOTER_REEL' if len(compatible)>=3 else 'DROITS_OU_VISUELS_INSUFFISANTS'
            elif record.get('statut')=='PRET':
                row['status']='STOCK_NON_RESTAURE'
        rows.append(row)
    counts={}
    for row in rows:counts[row['status']]=counts.get(row['status'],0)+1
    return {'counts':counts,'candidates':rows,'publication_allowed':False,
            'limit':'Le registre local exclut les réservations connues; il ne prouve pas l’historique Instagram. Les dossiers à annoter exigent encore sources par assertion et preuve visuelle.'}
def main():
    a=argparse.ArgumentParser();a.add_argument('--out',type=Path,required=True);x=a.parse_args()
    x.out.parent.mkdir(parents=True,exist_ok=True)
    report=inventory(bank(),read(STATE/'stock_photos_verifiees.json',{}),read(STATE/'programmes.json',{}),STATE)
    x.out.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print('REELS_INVENTORY',report['counts'])
if __name__=='__main__':main()
