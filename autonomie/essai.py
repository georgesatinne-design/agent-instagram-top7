"""Sonde non publiante exécutée dans le job de validation de la branche de réparation."""
from pathlib import Path
import tempfile
from .memoire import Memory
from .recherche import explore
from .pilote import plan,bounded,TaskTimeout
from .controle import reserve


def main():
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'sonde.json'
        memory=Memory(path)
        goals,tasks=plan(Path('.'),memory.now,reserve(memory.now))
        print('OBJECTIFS_CONTROLES',len(goals),'TRAVAUX',len(tasks))
        for kind in ('ACTUS','DOCUMENTS'):
            try:
                result=bounded(lambda key,n:explore(memory,key,n),kind,2,20)
            except TaskTimeout:
                print('RECHERCHE_INTERROMPUE',kind)
                continue
            memory.save()
            persisted=Memory(path).leads(kind)
            if len(persisted)!=result['pistes']:
                raise RuntimeError('Pistes non conservées')
            print('RECHERCHE_PUBLIQUE',kind,'LECTURES',result['lectures'],
                  'INDISPONIBLES',result['indisponibles'],'PISTES_RELUES',len(persisted))
            if not persisted:
                print('::warning::Collecte sans piste exploitable pour '+kind)


if __name__=='__main__':main()
