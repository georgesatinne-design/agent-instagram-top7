"""Régressions du flux documentaire, sans réseau ni contenu publié."""
import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

from anecdotes_auto import catalogue
from anecdotes_auto.decouverte_directe import run
from anecdotes_auto.decouverte_structuree import enrich, scenes_for
from anecdotes_auto.evenements import scan
from anecdotes_auto.preuves_persistantes import corroborate
import preparation_privee as prive
from autonomie.pilote import plan

NOW=dt.datetime(2027,1,5,12,tzinfo=dt.timezone.utc)
URL1='https://cartoons.osu.edu/exhibits/test'
URL2='https://www.loc.gov/exhibitions/test'

def fact(i):
    return {'id':f'archive-test-{i:03d}','hook':'Une archive de BD',
            'fait':f'Histoire de bande dessinée numéro {i}.','contexte':'Contexte historique vérifié.',
            'detail':'Document d’archive.','theme':'HISTOIRE','url_source':URL1,
            'preuve_courte':'Description historique documentée','type_preuve':'SOURCE_PRIMAIRE_OFFICIELLE'}

class Renouvellement(unittest.TestCase):
    def test_premiere_parution_deux_formulations(self):
        a='In 1905, the comic strip Little Nemo first appeared in the New York Herald'
        b='The comic strip Little Nemo debuted in the New York Herald in 1905'
        rows1,_=scan([a],URL1,'page a',NOW)
        rows2,_=scan([b],URL2,'page b',NOW)
        x=next(x for x in rows1 if x['preuve_structuree']['propriete']=='DEBUT')
        y=next(x for x in rows2 if x['preuve_structuree']['propriete']=='DEBUT')
        self.assertTrue(catalogue.valid_fact(x))
        self.assertEqual(x['id'],y['id'])
        self.assertIsNone(corroborate([x],NOW))
        verified=corroborate([x,y],NOW)
        self.assertIsNotNone(verified)
        self.assertTrue(catalogue.independent_proofs(verified))
        self.assertEqual(len(scenes_for(verified)),3)
        conflict,_=scan([b.replace('1905','1906')],URL2,'contradiction',NOW)
        self.assertIsNone(corroborate([x,*conflict],NOW))

    def test_pas_de_promotion_sans_bd_ou_assertion_positive(self):
        for phrase in ('In 1905, Little Nemo first appeared in the New York Herald',
                       'In 1905, the comic strip Little Nemo probably first appeared in the New York Herald'):
            rows,_=scan([phrase],URL1,'page',NOW)
            self.assertFalse(any(x['preuve_structuree']['propriete']=='DEBUT' for x in rows))

    def test_meme_universite_pas_de_double_preuve(self):
        self.assertEqual(catalogue.source_organization(URL1),
                         catalogue.source_organization('https://library.osu.edu/site/cartoons/'))
        self.assertTrue(catalogue.valid_url('https://kyotomm.jp/en/research/'))

    def test_grande_archive_ne_bloque_plus_la_prospection_privee(self):
        with tempfile.TemporaryDirectory() as td:
            state=Path(td)/'anecdotes_state';state.mkdir()
            rows=[fact(i) for i in range(251)]
            catalogue.write(state/'decouvertes.json',{'faits':rows})
            catalogue.write(state/'programmes.json',{str(i):{'fact_id':x['id'],'etat':'PROGRAMME'} for i,x in enumerate(rows)})
            catalogue.write(state/'pistes_editoriales.json',{'pistes':[{'url':URL1}]})
            with patch.object(prive,'ROOT',Path(td)),patch.object(prive,'_active',True),patch('anecdotes_auto.decouverte_directe.SOURCES',{}):
                fetch=Mock(return_value='<main><p>Archive documentaire.</p></main>')
                result=run(session=None,now=NOW,state=state,root=state,fetch_html=fetch,limit=1)
                self.assertEqual(result['etat'],'TERMINE')
                fetch.assert_called_once()
                session=Mock()
                session.get.return_value.json.return_value={'results':{'bindings':[]}}
                result=enrich(session=session,now=NOW,state=state,root=state,fetch_html=fetch)
                self.assertEqual(result['statut'],'TERMINE')
                session.get.assert_called_once()
            self.assertEqual(len(catalogue.read(state/'decouvertes.json')['faits']),251)

    def test_priorite_reconstitution_aux_deux_files(self):
        with tempfile.TemporaryDirectory() as td,patch('autonomie.pilote.agenda',return_value=[]):
            stock={'faits':12,'prets':5,'a_remplacer':3,'expiration_24h':0,'autonomes':2,'autonomes_illustres':2}
            goals,tasks=plan(Path(td),NOW,stock)
            self.assertEqual(goals['PHOTOS']['manquants'],8)
            self.assertEqual([x[0] for x in tasks[:2]],['DOCUMENTS','PHOTOS'])
            goals,tasks=plan(Path(td),NOW,{**stock,'faits':5})
            # Un nouveau fait peut devenir illustrable dans le même passage.
            self.assertEqual([x[0] for x in tasks[:2]],['DOCUMENTS','PHOTOS'])
            self.assertEqual(sum(x[0]=='PHOTOS' for x in tasks),1)
            _,tasks=plan(Path(td),NOW,{**stock,'prets':13,'faits':13})
            self.assertFalse(any(x[0] in ('DOCUMENTS','PHOTOS') for x in tasks))

    def test_interruption_conserve_la_premiere_preuve(self):
        with tempfile.TemporaryDirectory() as td:
            state=Path(td)/'anecdotes_state';state.mkdir()
            catalogue.write(state/'pistes_editoriales.json',{'pistes':[{'url':URL1,'priorite':10},{'url':URL2,'priorite':1}]})
            first='<main><p>In 1905, the comic strip Little Nemo first appeared in the New York Herald.</p></main>'
            second='<main><p>The comic strip Little Nemo debuted in the New York Herald in 1905.</p></main>'
            with patch.object(prive,'ROOT',Path(td)),patch.object(prive,'_active',True),patch('anecdotes_auto.decouverte_directe.SOURCES',{}):
                with self.assertRaises(KeyboardInterrupt):
                    run(session=None,now=NOW,state=state,root=state,fetch_html=Mock(side_effect=[first,KeyboardInterrupt]),limit=2)
                pending=catalogue.read(state/'preuves_directes_candidates.json',{})
                self.assertEqual(len(pending),1)
                self.assertIn(URL1,catalogue.read(state/'collecte_directe_etat.json')['visites'])
                result=run(session=None,now=NOW+dt.timedelta(hours=9),state=state,root=state,fetch_html=Mock(return_value=second),limit=2)
                self.assertEqual(result['nouveaux'],1)
                self.assertTrue(catalogue.independent_proofs(catalogue.read(state/'decouvertes.json')['faits'][0]))
