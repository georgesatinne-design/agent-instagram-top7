import unittest
from actus_9e_art.illustrations import candidate
from test_actus_illustrations import IllustrationTests
class ExtendedLicensesTests(unittest.TestCase):
    def test_sharealike_and_wrong_subject(self):
        item,page,meta=IllustrationTests().fixture()
        meta['LicenseShortName']['value']='CC BY-SA 4.0'
        meta['LicenseUrl']['value']='https://creativecommons.org/licenses/by-sa/4.0/'
        self.assertIsNotNone(candidate(page,'Sakamoto Days',item))
        page['title']='File:Sakamoto Days wax museum.jpg'
        self.assertIsNone(candidate(page,'Sakamoto Days',item))
