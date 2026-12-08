import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
from anecdotes_auto.index_catalogues import group_records,discover,merge_groups
class CatalogueIndexTests(unittest.TestCase):
    def test_only_three_distinct_open_objects_form_a_candidate(self):
        base={'isPublicDomain':True,'artistDisplayName':'Artist','portfolio':'Comic adventures','primaryImage':'https://images.metmuseum.org/test.jpg','title':'Scene'}
        rows=[dict(base,objectID=n) for n in (1,2,3)]
        self.assertEqual(len(group_records(rows)),1)
        self.assertEqual(group_records(rows[:2]+[rows[0]]),{})
        self.assertEqual(group_records(rows[:2]+[dict(rows[2],isPublicDomain=False)]),{})
        self.assertEqual(group_records(rows[:2]+[dict(rows[2],portfolio='Other comic')]),{})

    def test_partial_corpus_accumulates_across_independent_runs(self):
        base={'isPublicDomain':True,'artistDisplayName':'Artist','portfolio':'Comic adventures','primaryImage':'https://images.metmuseum.org/test.jpg','title':'Scene'}
        responses=[{'objectIDs':[1,2]},dict(base,objectID=1),dict(base,objectID=2),
                   {'objectIDs':[2,3]},dict(base,objectID=2),dict(base,objectID=3)]
        with tempfile.TemporaryDirectory() as td,patch('anecdotes_auto.index_catalogues.json_get',side_effect=responses):
            first=discover(state=Path(td),session=object())
            self.assertEqual(first['corpus'],{})
            self.assertEqual(len(first['groupes_partiels']),1)
            second=discover(state=Path(td),session=object())
            self.assertEqual(second['nouveaux_corpus'],1)
            self.assertEqual(len(next(iter(second['corpus'].values()))),3)
            self.assertEqual(second['groupes_partiels'],{})
            self.assertFalse((Path(td)/'decouvertes.json').exists())

    def test_duplicate_ids_and_untrusted_notice_are_normalized(self):
        rows=[{'id':1,'titre':'One','notice':'https://untrusted.invalid/'},{'id':1,'titre':'Two'}]
        self.assertEqual(merge_groups({'artist|series':rows}),{'artist|series':[{'id':1,'titre':'Two','notice':'https://www.metmuseum.org/art/collection/search/1'}]})

    def test_search_diagnostics_distinguish_empty_index_from_filtering(self):
        with tempfile.TemporaryDirectory() as td,patch('anecdotes_auto.index_catalogues.json_get',side_effect=[{'total':37,'objectIDs':[1]}, {'objectID':1,'isPublicDomain':True,'title':'Unrelated'}]):
            result=discover(state=Path(td),session=object())
            self.assertEqual(result['objets_total'],37)
            self.assertEqual(result['identifiants_recus'],1)
            self.assertEqual(result['notices_examinees'],1)
            self.assertEqual(result['notices_avec_serie'],0)
            self.assertEqual(result['corpus'],{})
