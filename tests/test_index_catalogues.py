import unittest
from anecdotes_auto.index_catalogues import group_records
class CatalogueIndexTests(unittest.TestCase):
    def test_only_three_distinct_open_objects_form_a_candidate(self):
        base={'isPublicDomain':True,'artistDisplayName':'Artist','portfolio':'Comic adventures','primaryImage':'https://images.metmuseum.org/test.jpg','title':'Scene'}
        rows=[dict(base,objectID=n) for n in (1,2,3)]
        self.assertEqual(len(group_records(rows)),1)
        self.assertEqual(group_records(rows[:2]+[rows[0]]),{})
        self.assertEqual(group_records(rows[:2]+[dict(rows[2],isPublicDomain=False)]),{})
        self.assertEqual(group_records(rows[:2]+[dict(rows[2],portfolio='Other comic')]),{})
