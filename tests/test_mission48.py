import datetime as dt
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch

import requests
from anecdotes_auto import notices
from anecdotes_auto.stock_reutilisable import droits_documentes
from autonomie import coffre
from autonomie.orchestrateur import fenetre,passage,trafic
from autonomie.veille_cycles import absences,PARIS


class Mission48(unittest.TestCase):
    def test_interruption_et_doublon(self):
        now=dt.datetime(2027,3,28,8,25,tzinfo=PARIS)
        self.assertEqual(fenetre(now).hour,1)
        with tempfile.TemporaryDirectory() as work:
            root=Path(work)
            first=Mock()
            second=Mock(side_effect=[KeyboardInterrupt(),None])
            phases=[('parents',first),('reserve',second)]
            finish=Mock()
            with self.assertRaises(KeyboardInterrupt):passage(root,now,phases,finish)
            self.assertTrue(passage(root,now+dt.timedelta(minutes=1),phases,finish))
            self.assertFalse(passage(root,now+dt.timedelta(minutes=2),phases,finish))
            first.assert_called_once()
            self.assertEqual(second.call_count,2)
            finish.assert_called_once_with(False)

    def test_retard_sept_heures_et_absence(self):
        now=dt.datetime(2027,1,6,16,30,tzinfo=PARIS)
        delayed=now.replace(hour=8,minute=20)
        journal={'2027-01-06':{delayed.isoformat():{'etat':'TERMINE'}}}
        self.assertEqual(fenetre(delayed).hour,1)
        self.assertEqual(absences(journal,now),[9])
        journal['2027-01-06'][now.isoformat()]={'etat':'TERMINE'}
        self.assertEqual(absences(journal,now),[])

    def test_source_et_independance_des_files(self):
        now=dt.datetime.now(dt.timezone.utc)
        with tempfile.TemporaryDirectory() as work:
            other=Mock()
            finish=Mock()
            with self.assertRaises(RuntimeError):
                passage(Path(work),now,[('source',Mock(side_effect=TimeoutError)),('reserve',other)],finish)
            other.assert_called_once()
            finish.assert_called_once_with(True)
        with self.assertRaises(ValueError):notices.extraire(b'<root/>',b'')
        with self.assertRaises(ValueError):notices.extraire(b'<!DOCTYPE x><root/>',b'')

    def test_isolation(self):
        original=requests.adapters.HTTPAdapter.send
        phase={}
        with patch.object(requests.adapters.HTTPAdapter,'send') as send:
            with trafic(phase):
                for host in ('api.buffer.com','www.instagram.com','GRAPH.FACEBOOK.COM'):
                    with self.assertRaises(requests.RequestException):
                        requests.get('https://'+host,timeout=1)
            send.assert_not_called()
        self.assertIs(requests.adapters.HTTPAdapter.send,original)
        self.assertEqual(phase['requetes'],0)

    def test_droits(self):
        rows=[dict(licence='CC0') for _ in range(3)]
        self.assertTrue(droits_documentes(rows))
        for licence in ['Droits non renseignés','CC BY 4.0','Tous droits réservés']:
            rows[1]['licence']=licence
            self.assertFalse(droits_documentes(rows))

    def test_index_et_retour_arriere(self):
        with tempfile.TemporaryDirectory() as work:
            a,b,c,d=[Path(work)/name for name in 'abcd']
            for root in (a,b,c,d):root.mkdir()
            (a/coffre.MARQUE).write_bytes(b'DIFFUSION INTERDITE\n')
            (a/'originaux').mkdir()
            (a/'originaux/ancien.bin').write_bytes(b'archive')
            (a/'originaux/preuve.bin').write_bytes(b'preuve')
            (a/'anecdotes_state').mkdir()
            (a/'anecdotes_state/test.json').write_text(json.dumps(hashlib.sha256(b'preuve').hexdigest()))
            coffre.sauvegarde(a,b)
            initial=json.loads((b/'index.json').read_bytes())
            coffre.sauvegarde(a,b,operationnel=True)
            self.assertEqual(coffre.restaure(c,b,operationnel=True),2)
            self.assertFalse((c/'originaux/ancien.bin').exists())
            coffre.sauvegarde(c,b,operationnel=True)
            self.assertEqual(json.loads((b/'index.json').read_bytes()),initial)
            self.assertEqual(coffre.restaure(d,b),3)
            self.assertEqual((d/'originaux/ancien.bin').read_bytes(),b'archive')
            (b/'actif.json').write_text('{}')
            with self.assertRaises(ValueError):coffre.actifs(b,initial)

    def test_notices_divergentes_et_pistes(self):
        xml=b'<root><recordData>ark:/12148/cb1234 Hokusai manga Manga comptant 15 vol. publiee entre 1814 et 1878 Katsushika Hokusai 1760-1849</recordData></root>'
        xml=xml.replace(b'publiee','publiée'.encode())
        html=b'<p>The series Hokusai manga had fifteen volumes. The first volume was published in 1814 and the tenth, which was supposed to be the final volume, in 1819. The series was so popular that the publishers added several more books, finally ending with volume 15 in 1878, long after Hokusai\'s death in1849.</p>'
        fact=notices.extraire(xml,html)
        self.assertTrue(notices.independent_proofs(fact))
        with self.assertRaises(ValueError):notices.extraire(xml,html.replace(b'1878',b'1877'))
        with patch.object(notices,'lire',return_value=b'{"api_url":"autre","name":"X"}'):
            self.assertIsNone(notices.piste(None,'GCD',0))
        with patch.object(notices,'lire',return_value=b'{"results":{"bindings":[]}}'):
            self.assertIsNone(notices.piste(None,'MAD',0))
