import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from autonomie.coffre import sauvegarde, restaure, controle, chemin, MARQUE
from anecdotes_auto.recoupement import paragraphes
from anecdotes_auto.preuves_persistantes import corroborate


class Reprise(unittest.TestCase):
    def test_refus_public(self):
        with patch('subprocess.check_output',return_value=b'{"full_name":"georgesatinne-design/illyadera-atelier-prive","private":false}'):
            with self.assertRaises(RuntimeError):
                controle()

    def test_relecture_et_corruption(self):
        with tempfile.TemporaryDirectory() as work:
            a,b,c,d = [Path(work)/name for name in 'abcd']
            for root in (a,b,c,d):
                root.mkdir()
            (a/MARQUE).write_bytes(b'DIFFUSION INTERDITE\n')
            (a/'originaux').mkdir()
            (a/'originaux/photo.bin').write_bytes(b'original')
            (a/'originaux/photo2.bin').write_bytes(b'original')
            self.assertEqual(sauvegarde(a,b),2)
            self.assertEqual(restaure(c,b),2)
            self.assertEqual((c/'originaux/photo.bin').read_bytes(),b'original')
            obj, = (b/'objets').iterdir()
            obj.write_bytes(b'corrompu')
            with self.assertRaises(ValueError):
                restaure(d,b)
            self.assertFalse((d/MARQUE).exists())
            for path in ('../stock.json','originaux/../x.bin','originaux/lance.py','.github/workflows/test.yml'):
                with self.assertRaises(ValueError):
                    chemin(a,path)

    def test_sources_et_roles(self):
        now=dt.datetime.now(dt.timezone.utc)
        left='<p>In 1968, NASA chose Alpha for a drawing. The following year, NASA astronauts named the Apollo 12 command module “Bravo,” and the lunar module, “Alpha”.</p>'
        right='<p>In May 1969, Apollo 12 astronauts flew to the Moon. The mission led the crew to name the lunar module “Alpha.” The Apollo command module was labeled “Bravo,” after a drawing.</p>'
        def parse(html,host):
            return list(paragraphes(html,'https://'+host+'/test/',now))
        a=parse(left,'schulzmuseum.org')
        b=parse(right,'www.nasa.gov')
        self.assertTrue(corroborate(a+b,now))
        self.assertIsNone(corroborate(a+a,now))
        self.assertIsNone(corroborate(a+parse(right.replace('1969','1970'),'www.nasa.gov'),now))
        self.assertIsNone(corroborate(a+parse(right.replace('Alpha','Delta'),'www.nasa.gov'),now))
        self.assertFalse(parse(right.replace('led','never led'),'www.nasa.gov'))

    def test_seul_le_workflow_prive_est_admis(self):
        from autonomie.coffre import DEPOT,contexte_interdit
        import os
        with patch.dict(os.environ,dict(GITHUB_ACTIONS='true',GITHUB_REPOSITORY=DEPOT,
                GITHUB_REF='refs/heads/main',GITHUB_EVENT_NAME='schedule',
                GITHUB_WORKFLOW_REF=DEPOT+'/.github/workflows/atelier.yml@refs/heads/main')):
            self.assertFalse(contexte_interdit())
            os.environ['GITHUB_EVENT_NAME']='pull_request'
            self.assertTrue(contexte_interdit())
            os.environ['GITHUB_REPOSITORY']='georgesatinne-design/agent-instagram-top7'
            os.environ['GITHUB_EVENT_NAME']='schedule'
            self.assertTrue(contexte_interdit())

    def test_annuaire_sans_preuve_libre(self):
        from anecdotes_auto.renvois import explorer
        from anecdotes_auto.catalogue import valid_url
        seed=[dict(id=str(n),fait='Une aventure de Mystere',url_source='https://schulzmuseum.org/timeline/') for n in range(2)]
        html='<li id="cite_note-1"><a href="https://www.nasa.gov/history/mystere/">Document</a><a href="https://invalide.test/">Copie</a></li>'
        refs,_=explorer(seed,0,lambda url:html)
        self.assertEqual(len(refs),2)
        for ref in refs:
            self.assertTrue(valid_url(ref['url']))
            self.assertFalse(valid_url(ref['annuaire']))
            self.assertNotIn('fait',ref)

    def test_sans_ecriture_hors_runner(self):
        import json,os
        from autonomie.coffre import DEPOT
        info=dict(full_name=DEPOT,private=True,visibility='private',fork=False,archived=False,permissions={'push':False})
        with patch.dict(os.environ,{'GITHUB_ACTIONS':''}),patch('subprocess.check_output',return_value=json.dumps(info)):
            with self.assertRaises(RuntimeError):
                controle()
