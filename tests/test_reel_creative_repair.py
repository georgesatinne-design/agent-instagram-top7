import unittest
from reel_creative_repair import alternative
class CreativeRepairTests(unittest.TestCase):
    def test_only_same_orientation_and_asset(self):
        def clip(region,angle=0):return {'region':region,'mode':'close','asset':'a','angle':angle}
        shots=[{'edit':[clip('a'),clip('b'),clip('c',180)]}]
        r=alternative({},shots)
        self.assertEqual(r[0]['edit'][1]['camera_from'],'a')
        self.assertNotIn('camera_from',r[0]['edit'][2])
        self.assertNotIn('camera_from',shots[0]['edit'][1])
