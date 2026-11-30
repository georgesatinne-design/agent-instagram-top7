import unittest
from reel_parolier import script
from reel_sync_story import align,tokens,CUES,shots
class SyncTests(unittest.TestCase):
    def setUp(self):
        self.story=script('krazykat-brique-amour')
        words=tokens(' '.join(b['text'] for b in self.story['beats']))
        self.heard=[(w,i*.30,(i+1)*.30,.95) for i,w in enumerate(words)]
        self.duration=len(words)*.30+.1
    def test_exact_cues_and_action(self):
        cues,cov=align(self.story,self.heard,self.duration)
        self.assertEqual(len(cues),len(CUES))
        self.assertEqual(len(shots(cues)),23)
        self.assertEqual(cov,1)
        throw=next(c for c in cues if c['visual']=='throw')
        self.assertGreater(throw['action'],throw['start'])
    def test_missing_hook_rejected(self):
        with self.assertRaises(ValueError):align(self.story,self.heard[3:],self.duration)
    def test_repeated_phrase_rejected(self):
        extra=[('intrus',3+i*.4,3+(i+1)*.4,.95) for i in range(7)]
        h=self.heard[:10]+extra+[(w,a+2.8,b+2.8,p) for w,a,b,p in self.heard[10:]]
        with self.assertRaises(ValueError):align(self.story,h,self.duration+2.8)
