import unittest
from reel_benchmark_acquisition import rights
def meta(label,url,artist=''):
    return {k:{'value':v} for k,v in [('LicenseShortName',label),('LicenseUrl',url),('Artist',artist)]}
class BenchmarkTests(unittest.TestCase):
    def test_open_licenses_only(self):
        self.assertTrue(rights(meta('CC0','https://creativecommons.org/publicdomain/zero/1.0/')))
        self.assertTrue(rights(meta('CC BY 4.0','https://creativecommons.org/licenses/by/4.0/','Artist')))
        self.assertFalse(rights(meta('CC BY 4.0','https://creativecommons.org/licenses/by/4.0/')))
        self.assertFalse(rights(meta('CC BY-NC 4.0','https://creativecommons.org/licenses/by-nc/4.0/','Artist')))
        self.assertFalse(rights(meta('Public domain','https://creativecommons.org/publicdomain/mark/1.0/')))
