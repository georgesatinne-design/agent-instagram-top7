import datetime as dt,json,unittest
from pathlib import Path
from manga_pipeline_auto import compute_movements
from comics_sources_periodiques import collect_one,BDFUGUE_CHART
from comics_score_periodique import calculer
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
class ContinuityRealTests(unittest.TestCase):
    def test_actual_two_manga_weeks(self):
        old=json.loads((ROOT/'manga_history/semaines/2026-11-15.json').read_text())
        current=json.loads((ROOT/'manga_history/semaines/2026-11-22.json').read_text())
        compute_movements(current,old,published_previous=True)
        self.assertEqual([x['mouvement'] for x in current['titres']],['STABLE','STABLE','ENTRÉE TOP','ENTRÉE TOP','−1 PL.','ENTRÉE TOP','−1 PL.'])
        self.assertEqual(current['perimetre_variations'],'SELECTIONS_TOP7')
        compute_movements(current,current,published_previous=True)
        self.assertFalse(current['variations_verifiees'])
    def test_thursday_rolling_fallback_not_7_day(self):
        rows=[{'rang':i,'titre':f'Comic {i}','editeur':'Urban Comics'} for i in range(1,6)]
        with patch('comics_sources_hebdo.parse_bdfugue',return_value=rows):
            data,proof=collect_one('HEBDO',now=dt.datetime(2026,12,3,9,tzinfo=dt.timezone.utc),fetcher=lambda url:'<html></html>')
        self.assertEqual(data['edition'],'COMICS_HEBDO_2026_W48')
        self.assertIn('30 JOURS',data['periode_label'])
        self.assertEqual(data['mode_interne'],'BDFUGUE_HEBDO_30J')
        self.assertTrue(calculer(data,proof,[{'rang':i,'ok':True} for i in range(1,6)],today=dt.date(2026,12,3))['autorise_publication'])
