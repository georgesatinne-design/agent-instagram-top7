import datetime as dt
import os
import unittest
from unittest.mock import patch
from calendrier_editorial import reels_enabled
from autonomie.validation import prioriser_dossiers


class StabilisationPriorites(unittest.TestCase):
    def test_video_suspendue_explicitement(self):
        with patch.dict(os.environ, {'ILLYADERA_REELS_ENABLED':'0'}):
            self.assertFalse(reels_enabled())
        with patch.dict(os.environ, {'ILLYADERA_REELS_ENABLED':'1'}):
            self.assertFalse(reels_enabled())

    def test_une_reprise_ne_bloque_pas_tous_les_dossiers(self):
        first=('a','ACTUS',dt.date(2026,12,21))
        second=('b','MANGA',dt.date(2026,12,22))
        third=('c','COMICS_HEBDO',dt.date(2026,12,24))
        records={'a':{'etat':'ECHEC'},'b':{'etat':'ATTENTE_SOURCE'}}
        self.assertEqual(prioriser_dossiers([third,second,first],records,2),[first,third])
        self.assertEqual(prioriser_dossiers([third,second,first],records,1),[first])
        self.assertEqual(prioriser_dossiers([first],records,0),[])

    def test_echeances_normales_preservees(self):
        jobs=[('a','ACTUS',dt.date(2026,12,21)),('b','MANGA',dt.date(2026,12,22)),('c','BD',dt.date(2026,12,25))]
        self.assertEqual(prioriser_dossiers(jobs,{},2),jobs[:2])
