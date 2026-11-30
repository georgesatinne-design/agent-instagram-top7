import unittest
from actus_9e_art.illustrations import candidate,queries
class IllustrationTests(unittest.TestCase):
    def fixture(self):
        item={'title':'Sakamoto Days prend fin','url':'https://www.manga-news.com/test'}
        meta={k:{'value':v} for k,v in {'ImageDescription':'Sakamoto Days official artwork','Artist':'Artist','LicenseShortName':'CC BY 4.0','LicenseUrl':'https://creativecommons.org/licenses/by/4.0/'}.items()}
        page={'title':'File:Sakamoto Days.jpg','imageinfo':[{'extmetadata':meta,'url':'https://upload.wikimedia.org/wikipedia/commons/a/ab/Test.jpg','descriptionurl':'https://commons.wikimedia.org/wiki/File:Test.jpg'}]}
        return item,page,meta
    def test_exact_subject_and_licence(self):
        item,page,meta=self.fixture()
        self.assertIn('Sakamoto Days',queries(item))
        self.assertIsNotNone(candidate(page,'Sakamoto Days',item))
        self.assertIsNone(candidate(page,'Other Manga',item))
        meta['LicenseShortName']['value']='All rights reserved'
        self.assertIsNone(candidate(page,'Sakamoto Days',item))
    def test_ai_rejected(self):
        item,page,meta=self.fixture()
        meta['ImageDescription']['value']+=' AI-generated'
        self.assertIsNone(candidate(page,'Sakamoto Days',item))
