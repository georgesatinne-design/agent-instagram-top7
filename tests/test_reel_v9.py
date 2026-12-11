import unittest
from reel_director import direct
from reel_retention import watch_seconds,analyze_curve
from reel_video_archives import eligible
class V9Tests(unittest.TestCase):
    def test_director_uses_scene_alternative(self):
        archives={1:(None,{'page':1}),3:(None,{'page':3}),6:(None,{'page':3})}
        beats=[{'scene':1,'page':1,'frames':90,'text':'Accroche'},{'scene':3,'page':3,'frames':90,'text':'En 1938.'}]
        out=direct(beats,archives)
        self.assertEqual([x['page'] for x in out[1]['visual_plan']],[3,6])
        self.assertEqual(out[1]['visual_plan'][-1]['end'],90)
    def test_no_fake_curve(self):
        self.assertEqual(analyze_curve([],{'duration':20}),[])
        self.assertEqual(watch_seconds({'metrics':[{'type':'averageTimeWatched','value':12,'unit':'seconds'}]}),12)
    def test_drop_mapped_to_scene(self):
        timeline={'duration':6,'fps':30,'beats':[{'frames':90,'scene':1},{'frames':90,'scene':2}]}
        curve=[{'second':0,'percent':100},{'second':2,'percent':98},{'second':4,'percent':78},{'second':6,'percent':75}]
        self.assertEqual(analyze_curve(curve,timeline)[0]['scenes'],[1,2])
    def test_unrelated_or_unverified_clip_rejected(self):
        self.assertFalse(eligible({'title':'Autre','imageinfo':[{'url':'https://upload.wikimedia.org/test.webm','mime':'video/webm','size':20,'extmetadata':{}}]},(3,'ARCHIVE','Krazy Kat',('krazy kat',),('herriman',))))
