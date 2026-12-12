import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from anecdotes_auto import archives_institutionnelles as a
from anecdotes_auto.catalogue import bank,curated_proofs
from comics_sources_periodiques import probe_rolling_chart,SourceError,BDFUGUE_CHART_ALTERNATE
from comics_pipeline_periodique import _enrich_monthly

class ArchiveContinuityTests(unittest.TestCase):
    def test_met_checks_identity_rights_and_exact_plate(self):
        ids=a.MET_CORPORA['hogarth-heritage-huit-images'][1]
        def metadata(session,url):
            oid=int(url.rsplit('/',1)[-1])
            plate=dict(ids)[oid]
            return json.dumps({'objectID':oid,'isPublicDomain':plate!=2,'artistDisplayName':'William Hogarth','title':f"A Rake's Progress, Plate {plate}",'primaryImageSmall':f'https://images.metmuseum.org/{oid}.jpg'}).encode()
        with patch.object(a,'request',side_effect=metadata):
            result=list(a.sources('hogarth-heritage-huit-images',object()))
        self.assertEqual(len(result),2)
        self.assertTrue(all(x[2]=='Domaine public — Met Open Access (CC0)' for x in result))
    def test_archive_facts_with_distinct_notices(self):
        facts={f['id']:f for f in bank()}
        for k,(series,rows) in a.MET_CORPORA.items():
            self.assertTrue(curated_proofs(facts[k]))
            self.assertGreaterEqual(len({oid for oid,plate in rows}),3)
    def test_rolling_probe_does_not_invent_success(self):
        def unavailable(url):raise SourceError('403')
        self.assertEqual(probe_rolling_chart(unavailable)['etat'],'SOURCE_INDISPONIBLE')
    def test_product_metadata_secondary_host(self):
        from comics_sources_periodiques import SourceError
        data={'mode_interne':'BDFUGUE_HEBDO_30J','titres':[{'titre':'Example comic','url_produit':'https://www.bdfugue.com/example'}]}
        def enrich(book,fetcher):
            if 'www.bdfugue.com' in book['url_produit']:raise SourceError('403')
            book['editeur']='Urban Comics';book['ean']='9782749958200'
        with patch('comics_pipeline_auto.enrich_product',side_effect=enrich):
            _enrich_monthly(data)
        self.assertEqual(data['titres'][0]['editeur'],'Urban Comics')
        self.assertIn('api.bdfugue.com',data['titres'][0]['url_produit'])

    def test_panne_archive_preservee_apres_repli_infructueux(self):
        from anecdotes_auto import recherche_images as ri
        from anecdotes_auto.photos_reelles import PhotosIndisponibles
        with patch.object(a,'resolve',side_effect=PhotosIndisponibles('Corpus 2/3 : Source temporairement indisponible')), \
             patch('anecdotes_auto.photos_reelles.resolve',side_effect=PhotosIndisponibles('Scénario absent')), \
             patch.object(ri,'discover',side_effect=PhotosIndisponibles('Droits inconnus')):
            with self.assertRaisesRegex(PhotosIndisponibles,'temporairement indisponible.*Droits inconnus'):
                ri.resolve_avance({'id':'little-nemo-reves-journal'},session=object())
