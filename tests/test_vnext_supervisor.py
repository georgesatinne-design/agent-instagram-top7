import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from pilotage_illyadera import documentary_health

class DocumentaryHealthTests(unittest.TestCase):
    def test_reports(self):
        now=dt.datetime(2026,11,29,18,tzinfo=dt.timezone.utc)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            state=root/'anecdotes_state'
            state.mkdir()
            self.assertEqual(documentary_health(root,now)['phototheque']['etat'],'INCONNU')
            path=state/'stock_photos_rapport.json'
            for age,ready,expected in [(2,3,'RESERVE_INSUFFISANTE'),(2,10,'OBJECTIF_ATTEINT'),(41,10,'RAPPORT_ANCIEN')]:
                path.write_text(json.dumps({'date':(now-dt.timedelta(hours=age)).isoformat(),'prets_en_stock':ready,'stock_cible':10}))
                self.assertEqual(documentary_health(root,now)['phototheque']['etat'],expected)
            (state/'collecte_rapport.json').write_text(json.dumps({'controle_date_utc':now.isoformat(),'decouverte_directe':{'nouveaux':0},'decouverte_structuree':{'nouveaux':0,'statut':'INDEX_INDISPONIBLE'}}))
            self.assertEqual(documentary_health(root,now)['decouverte']['index'],'INDEX_INDISPONIBLE')
            path.write_text('invalid json')
            self.assertEqual(documentary_health(root,now)['phototheque']['etat'],'INCONNU')
