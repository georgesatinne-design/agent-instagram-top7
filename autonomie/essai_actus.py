"""Contrôle du prochain numéro en copie isolée. Aucun export de médias."""
from .memoire import Memory, ROOT
from .controle import agenda
from .validation import produce, load_json

if __name__ == '__main__':
    if (ROOT/'.git').exists():
        raise SystemExit('Copie isolée requise')
    now = Memory().now
    day = next(d.date() for k,d,s,_ in agenda(ROOT,now,past=0,future=14)
               if k=='ACTUS' and s=='A_PREPARER')
    result = produce('ACTUS', day, now)
    plan = load_json(ROOT/'sorties/actus_9e_art/plan.json')
    print('BILAN_ACTUS', day, len(plan['sujets']), 'sujets',
          len({s['source'] for s in plan['sujets']}), 'sources',
          len(plan['preuves_images']), 'images', result['pages'], 'pages',
          'story_sha256',result['story']['story_sha256'])
