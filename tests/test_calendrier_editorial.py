import datetime as dt
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from calendrier_editorial import (PARIS,reserved_kind,slot_on,next_weekly,
    validate_slot,frozen_slot,assert_arbitrated)
from anecdotes_auto.calendrier import target_date_time,eligible
from manga_buffer_auto import mardi_suivant
from comics_buffer_periodique import next_slot
from illyadera_queue import planned_slots

class CalendrierEditorialTests(unittest.TestCase):
    def test_semaine_complete(self):
        first=dt.date(2026,12,7)
        self.assertEqual([reserved_kind(first+dt.timedelta(days=i)) for i in range(7)],
                         ['ACTUS','MANGA',None,'COMICS_HEBDO','BD',None,None])
        self.assertEqual([slot_on(first+dt.timedelta(days=i)).hour for i in range(7)],
                         [18,18,18,18,17,18,18])
        self.assertIsNone(reserved_kind(dt.date(2026,12,20)))

    def test_dimanche_libre_sans_deplacement(self):
        from autonomie.controle import agenda
        for day in (dt.date(2026,12,13),dt.date(2027,7,11)):
            due=slot_on(day)
            now=due.replace(hour=8)
            self.assertIsNone(reserved_kind(day))
            self.assertEqual(eligible(day,now,[]),(True,'JOUR_LIBRE'))
            self.assertFalse(eligible(day,now,[{'id':'occupe'}])[0])
            self.assertFalse(eligible(day,due-dt.timedelta(minutes=30),[])[0])
            validate_slot('ANECDOTE',due,now=now)
            with self.assertRaises(ValueError):validate_slot('COMICS_HEBDO',due,now=now)
            with tempfile.TemporaryDirectory() as td:
                root=Path(td)
                self.assertEqual([(k,s) for k,_,s,_ in agenda(root,now,0,0)],
                                 [('ANECDOTE','A_PREPARER'),('STORY','A_PREPARER')])
                self.assertFalse(list(root.iterdir()))
                path=root/'sorties/validation'/day.isoformat()/'validation.json'
                path.parent.mkdir(parents=True)
                old=json.dumps(dict(module='COMICS_MENSUEL',date=day.isoformat()))
                path.write_text(old)
                self.assertEqual([s for _,_,s,_ in agenda(root,now,0,0)],['CONFLIT','CONFLIT'])
                self.assertEqual(path.read_text(),old)

    def test_hiver_ete(self):
        for day,utc_hour in [(dt.date(2026,11,27),16),(dt.date(2027,7,2),15)]:
            self.assertEqual(target_date_time(day).astimezone(dt.timezone.utc).hour,utc_hour)
        self.assertEqual(mardi_suivant(dt.datetime(2026,11,26,10,tzinfo=PARIS)),
                         '2026-12-01T17:00:00.000Z')

    def test_arbitrage_bd_identique(self):
        now=dt.datetime(2026,11,27,16,20,tzinfo=PARIS)
        self.assertEqual(planned_slots('BD',now),['2026-12-04T16:00:00.000Z'])


    def test_categorie_et_heure_refusees(self):
        now=dt.datetime(2026,12,1,9,tzinfo=PARIS)
        with self.assertRaises(ValueError):validate_slot('BD','2026-12-01T17:00:00Z',now=now)
        with self.assertRaises(ValueError):validate_slot('MANGA','2026-12-01T16:00:00Z',now=now)
        self.assertEqual(eligible(dt.date(2026,12,1),now,[]),(True,'PROVISOIRE_TOP'))
        self.assertFalse(eligible(dt.date(2026,12,1),now,[{}])[0])

    def test_creneau_fige_et_expiration(self):
        due='2026-12-01T17:00:00.000Z'
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'plan.json';p.write_text(json.dumps({'slots':[due]}))
            with patch.dict(os.environ,{'ILLYADERA_SLOT_PLAN':str(p)}):
                now=dt.datetime(2026,12,1,10,tzinfo=PARIS)
                self.assertEqual(frozen_slot('MANGA','2026-12-08T17:00:00.000Z',now=now),due)
                self.assertEqual(assert_arbitrated('MANGA',due,now=now),due)
                with self.assertRaises(RuntimeError):
                    assert_arbitrated('MANGA','2026-12-08T17:00:00.000Z',now=now)
                with self.assertRaises(ValueError):
                    frozen_slot('MANGA','2026-12-08T17:00:00.000Z',now=dt.datetime(2026,12,1,17,30,tzinfo=PARIS))

if __name__=='__main__':unittest.main()
