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
        m.data["actions"]={}
        date=now+dt.timedelta(hours=6)
        slots=[('ANECDOTE',date,'A_PREPARER',{}),('STORY',date,'A_PREPARER',{})]
        with patch('autonomie.controle.agenda',return_value=slots):
            k,kind,day=list(upcoming(m))[0]
            m.data['actions'][k]={'etat':'DOSSIER_VERIFIE'}
            self.assertFalse(list(upcoming(m)))

    def test_classement_relatif_et_sortie_interdite(self):
        import datetime as dt
        import tempfile
        from autonomie import validation as v
        with tempfile.TemporaryDirectory() as tmp,patch.object(v,'ROOT',Path(tmp).resolve()):
            folder=Path('sorties/comics/COMICS')
            (v.ROOT/folder).mkdir(parents=True)
            (v.ROOT/folder/'post_manifest.json').write_text('{"ready_to_stage":true,"source_validated":true,"category":"COMICS","cadence":"MENSUEL","pages":[]}')
            (v.ROOT/folder.parent/'classement_comics.json').write_text('{"edition":"test","mode_interne":"BDFUGUE_30J"}')
            with patch.object(v,'verify_pages',return_value=[Path('page')]*8),patch.object(v,'digest',return_value='sha'),patch.object(v,'story',return_value={}):
                result=v.inspect_parent('COMICS_MENSUEL',dt.date(2026,12,13),folder)
                self.assertEqual(result['dossier'],str(folder))
                self.assertTrue(result['glissant'])
                with self.assertRaisesRegex(ValueError,'hors de la copie'):
                    v.inspect_parent('COMICS_MENSUEL',dt.date(2026,12,13),Path('../ailleurs'))

    def test_supervision_sans_recu_et_sans_perte_du_calendrier(self):
        import datetime as dt
        import tempfile
        from autonomie.memoire import Memory
        from autonomie.controle import coordonner
        now=dt.datetime(2026,12,12,9,tzinfo=dt.timezone.utc)
        with tempfile.TemporaryDirectory() as tmp:
            m=Memory(Path(tmp)/'memoire.json',now)
            m.data['objectifs']['MARKETING']='MESURES_ABSENTES_OU_ANCIENNES'
            details=dict(date='2026-12-12',pages=5,empreintes=[str(i)*64 for i in range(5)],
                         story=dict(parent_sha256='0'*64,story_sha256='b'*64))
            m.data['actions']['VALIDATION@2026-12-12']=dict(module='ANECDOTE',date=now.isoformat(),etat='DOSSIER_VERIFIE',details=details)
            key='STORY@2026-12-12'
            row=coordonner(m,tmp)[key]
            self.assertEqual(row['calendrier'],'A_PREPARER')
            self.assertTrue(row['simulation'])
            m.save()
            self.assertEqual(m.data,Memory(m.path,now).data)
            details['story']['parent_sha256']='a'*64
            self.assertEqual(coordonner(m,tmp)[key]['controle'],'PREUVE_INCOMPLETE')
