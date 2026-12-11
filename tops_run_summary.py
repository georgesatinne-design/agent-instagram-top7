"""Rapport des résultats Manga/Comics : distingue collecte, prêt et confirmation."""
import json
import os
import sys
from pathlib import Path

def summarize(root):
    results=[]
    for p in sorted(Path(root).glob('*/ETAT.json')):
        try:
            state=json.loads(p.read_text(encoding='utf8'))
            if not isinstance(state,dict):raise ValueError('Etat invalide')
        except (OSError,ValueError):
            results.append({'edition':p.parent.name,'etat':'RAPPORT_ILLISIBLE'});continue
        confirmed=[]
        for rec in p.parent.glob('*/RECU_BUFFER.json'):
            try:
                obj=json.loads(rec.read_text(encoding='utf8'))
                if isinstance(obj,dict) and obj.get('statut')=='POST_PROGRAMME' and obj.get('edition')==state.get('edition') and obj.get('id_buffer'):confirmed.append(obj)
            except (OSError,ValueError,AttributeError,TypeError):continue
        outcome=('RECU_CONFIRME' if len(confirmed)==1 else 'RECUS_AMBIGUS' if confirmed else
                 'PRET_SANS_CONFIRMATION' if state.get('pret_buffer') else 'NON_ENVOYE')
        # Une édition déjà traitée n'est pas un échec de ce cycle.
        action=state.get('action',state.get('actions','NON_DOCUMENTEE'))
        if outcome=='NON_ENVOYE' and action in ('EDITION_DEJA_PROGRAMMEE','EDITION_DEPASSEE','EDITION_RESERVEE'):
            outcome={'EDITION_DEJA_PROGRAMMEE':'DEJA_PROGRAMMEE_SELON_ETAT',
                     'EDITION_DEPASSEE':'EDITION_DEPASSEE',
                     'EDITION_RESERVEE':'ATTENTE_RECONCILIATION'}[action]
        results.append({'edition':state.get('edition',p.parent.name),'etat':outcome,
                        'action':state.get('action',state.get('actions','NON_DOCUMENTEE')),
                        'couvertures':state.get('couvertures')})
    return results or [{'edition':'AUCUNE','etat':'AUCUN_RAPPORT_DE_COLLECTE'}]

def main():
    kind,root=sys.argv[1:]
    results=summarize(root)
    print(json.dumps(results,ensure_ascii=False))
    for item in results:
        if item['etat'] in ('NON_ENVOYE','PRET_SANS_CONFIRMATION','AUCUN_RAPPORT_DE_COLLECTE','RAPPORT_ILLISIBLE','RECUS_AMBIGUS') and item.get('action') not in ('EDITION_DEJA_PROGRAMMEE','EDITION_DEPASSEE','EDITION_RESERVEE'):
            print('::warning::Résultat fonctionnel non confirmé : '+str(item['edition'])+' '+item['etat'])
    path=os.environ.get('GITHUB_STEP_SUMMARY')
    if path:
        with open(path,'a',encoding='utf8') as f:
            f.write('## '+kind+' — résultat de production\n\n')
            for item in results:
                f.write('- '+str(item['edition'])+': '+item['etat']+' ('+str(item.get('action',''))+')\n')
            f.write('\nUn reçu confirme la programmation, pas la diffusion Instagram.\n')
if __name__=='__main__':main()
