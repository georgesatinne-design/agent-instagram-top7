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
        self.assertEqual(data['edition'],'OBSERVATION_30J_2026-12-03')
        self.assertIn('30 JOURS',data['periode_label'])
        self.assertEqual(data['mode_interne'],'BDFUGUE_HEBDO_30J')
        self.assertFalse(calculer(data,proof,[{'rang':i,'ok':True} for i in range(1,6)],today=dt.date(2026,12,3))['autorise_publication'])

    def test_general_ranks_from_real_archives(self):
        from evolutions_ventes import general_movements
        old=json.loads((ROOT/'manga_history/semaines/2026-11-15.json').read_text())
        current=json.loads((ROOT/'manga_history/semaines/2026-11-22.json').read_text())
        # L'archive de production évolue : simuler explicitement la perte du Top 200.
        old.pop('rangs_generaux',None)
        def offline(url):raise ValueError('archive inaccessible')
        general_movements(current,old,getter=offline)
        self.assertEqual([b['mouvement_general'] for b in current['titres']],['STABLE','STABLE','NON DOCUMENTÉ','NON DOCUMENTÉ','−15 PL.','NON DOCUMENTÉ','−44 PL.'])
        self.assertFalse(current['variations_generales_completes'])
    def test_complete_general_snapshot(self):
        from evolutions_ventes import full_ranks,general_movements
        def isbn(n):
            base='978'+str(n).zfill(9)
            return base+str((-sum(int(x)*(1 if i%2==0 else 3) for i,x in enumerate(base)))%10)
        rows=[{'ean':isbn(i),'rang':i} for i in range(1,201)]
        self.assertEqual(len(full_ranks(rows)),200)
        self.assertIsNone(full_ranks(rows[:-1]))
        p={'source':'same','debut_ventes':'2026-11-09','fin_ventes':'2026-11-15','rangs_generaux':rows}
        d={'source':'same','debut_ventes':'2026-11-16','titres':[{'ean':isbn(50),'rang_general_livres':10},{'ean':isbn(201),'rang_general_livres':3}]}
        general_movements(d,p)
        self.assertEqual([b['mouvement_general'] for b in d['titres']],['+40 PL.','ENTRÉE TOP 200'])
        self.assertTrue(d['variations_generales_completes'])

    def test_comics_rolling_secondary_access(self):
        from comics_sources_periodiques import rolling_chart,BDFUGUE_CHART_ALTERNATE,SourceError
        calls=[]
        def getter(url):
            calls.append(url)
            if url==BDFUGUE_CHART:raise SourceError('HTTP indisponible')
            return '<html>palmarès</html>'
        rows=[{'titre':f'Comic {i}'} for i in range(5)]
        with patch('comics_sources_hebdo.parse_bdfugue',return_value=rows):
            _,actual,url=rolling_chart(getter,count=5)
        self.assertEqual(actual,rows)
        self.assertEqual(url,BDFUGUE_CHART_ALTERNATE)
        self.assertEqual(calls,[BDFUGUE_CHART,BDFUGUE_CHART_ALTERNATE])
