import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from illyadera_queue import free_capacity_for_priority
from journal_publication import reconcile_intents
from controle_file import final_guard
from audit_buffer import report
from test_illyadera_queue import FakeBuffer, make_post, owned, TODAY, at

class JournalPublicationTests(unittest.TestCase):
    def test_reprise_intention_historique_sans_suppression(self):
        posts=[make_post(i,i+2) for i in range(10)]
        for present in (True,False):
            registry=owned(posts,9)
            rec=next(iter(registry.values()))
            rec.update(etat='LIBERATION_EN_COURS',intention_liberation=dict(
                id_buffer=posts[9]['id'],due_at=posts[9]['dueAt'],priorite='MANGA'))
            self.assertEqual(reconcile_intents(registry,posts if present else [],TODAY)[0]['etat'],
                             'PROGRAMME' if present else 'LIBERATION_A_VERIFIER')

    def test_guard_refuse_post_manuel_et_plafond(self):
        due='2026-12-01T17:00:00.000Z'
        def guard(b):
            return final_guard('MANGA',due,api_key='x',channel_id='chan',post=None,buffer=b,now=TODAY)
        self.assertTrue(guard(FakeBuffer([])))
        with self.assertRaises(RuntimeError):guard(FakeBuffer([make_post(1,5)]))
        with self.assertRaises(RuntimeError):guard(FakeBuffer([make_post(i,i+10) for i in range(10)]))

    def test_audit_sans_texte_ni_id(self):
        posts=[make_post(1,5,'📚 TOP 7 MANGA'),make_post(2,5,'Publication manuelle')]
        result=report(posts)
        self.assertEqual(result['jours_avec_plusieurs_posts'],1)
        self.assertEqual(result['contenus_hors_calendrier'],0)
        self.assertNotIn('Publication manuelle',json.dumps(result))
        self.assertNotIn('post1',json.dumps(result))

if __name__=='__main__':unittest.main()
