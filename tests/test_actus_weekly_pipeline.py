import datetime as dt
import unittest
from unittest.mock import patch
from actus_9e_art.collecte import choose_illustrated
from actus_9e_art.book_images import discover_books
class WeeklyPipelineTests(unittest.TestCase):
    def test_replacement_preserves_five(self):
        pool=[{'url':str(i)} for i in range(6)]
        with patch('actus_9e_art.collecte.select',side_effect=lambda items,*a,**k:items[:5]):
            result=choose_illustrated(pool,dt.date(2026,12,7),[],lambda x:x['url']!='0')
        self.assertEqual([x['url'] for x in result],['1','2','3','4','5'])
    def test_catalogue_crosscheck(self):
        item={'title':'Detroit Roma remporte un prix','body':'Detroit Roma','url':'https://example.com/news'}
        responses=['{"docs":[{"title":"Detroit Roma","author_name":["Elene Usdin"],"isbn":["9782377319145"]}]}','{"items":[{"volumeInfo":{"title":"Detroit Roma","authors":["Elene Usdin"],"industryIdentifiers":[{"identifier":"9782377319145"}]}}]}']
        with patch('actus_9e_art.book_images.fetch_public',side_effect=responses):
            rows=list(discover_books(item,None,['Detroit Roma']))
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['recoupement']['isbn'],'9782377319145')
