import datetime as dt
import unittest
from unittest.mock import Mock,patch
from anecdotes_auto.edition_durable import reserve_edit,recover_edit
class EditionDurableTests(unittest.TestCase):
    def test_uncertain_edit_not_replayed(self):
        now=dt.datetime(2026,11,29,tzinfo=dt.timezone.utc)
        old={'id_buffer':'x','texte_public':'📚 ANECDOTE DU 9e ART ancien','due_at':'2026-12-01T17:00:00Z'}
        new={**old,'texte_public':'📚 ANECDOTE DU 9e ART nouveau','ancien_texte_public':old['texte_public'],'revision':'new'}
        registry={'2026-12-01':old}
        persist=Mock()
        with patch('anecdotes_auto.edition_durable.checkpoint'):
            reserve_edit(registry,'2026-12-01',old,new,now,persist=persist,path='unused')
            with self.assertRaises(RuntimeError):recover_edit(registry,'2026-12-01',[],now,persist=persist,path='unused')
            self.assertTrue(new.get('intention_envoi'))
            post={'id':'x','status':'scheduled','dueAt':new['due_at'],'text':new['texte_public'],'metadata':{'type':'post'}}
            self.assertTrue(recover_edit(registry,'2026-12-01',[post],now,persist=persist,path='unused'))
            self.assertEqual(new['etat'],'PROGRAMME')
