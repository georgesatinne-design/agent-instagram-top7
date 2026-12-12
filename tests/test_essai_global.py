import os
import unittest
from unittest.mock import patch
from pathlib import Path
import requests

class Verrous(unittest.TestCase):
    def test_ancienne_story_et_transport(self):
        import stories_illyadera as stories
        from reseau_illyadera import graphql_request
        with patch.dict(os.environ,{'GITHUB_ACTIONS':'true'}),patch.object(stories,'send') as send,patch.object(stories,'prepare') as prepare:
            for cmd in ('send','prepare'):
                with patch('sys.argv',['stories_illyadera',cmd]),self.assertRaises(SystemExit):
                    stories.main()
            send.assert_not_called()
            prepare.assert_not_called()
        with patch('requests.sessions.Session.send') as send:
            for operation in ('query Posts { posts }','mutation Test { example }'):
                with self.assertRaises(requests.RequestException):
                    graphql_request(requests.post,'https://api.buffer.com',query=operation)
            send.assert_not_called()

    def test_interdiction_de_produire_dans_le_checkout(self):
        from autonomie.validation import cycle
        from autonomie.memoire import Memory
        with patch.object(Path,'exists',return_value=True),self.assertRaises(RuntimeError):
            cycle(Memory())

    def test_relance_ne_reproduit_pas_un_dossier(self):
        from autonomie.validation import upcoming
        from autonomie.memoire import Memory
        import datetime as dt
        now=dt.datetime(2026,12,12,9,tzinfo=dt.timezone.utc)
        m=Memory(now=now)
        date=now+dt.timedelta(hours=6)
        slots=[('ANECDOTE',date,'A_PREPARER',{}),('STORY',date,'A_PREPARER',{})]
        with patch('autonomie.controle.agenda',return_value=slots):
            k,kind,day=list(upcoming(m))[0]
            m.data['actions'][k]={'etat':'DOSSIER_VERIFIE'}
            self.assertFalse(list(upcoming(m)))
