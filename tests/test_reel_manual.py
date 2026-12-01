import json,unittest,copy
from pathlib import Path
from reel_manual import validate_brief,score_subject,policy
from reel_manual_performance import ratios,compare,experiment
from reel_motion_continuous import text_layout,SAFE
from PIL import Image,ImageDraw
M=json.loads((Path(__file__).resolve().parents[1]/'reel_storyboards/krazykat.json').read_text())
class ManualTest(unittest.TestCase):
    def test_real_brief(self):
        r=validate_brief(M);self.assertEqual(r['hook_count'],5);self.assertFalse(r['score']['weighted_100']>100)
    def test_facts_over_score(self):
        x=copy.deepcopy(M);x['editorial']['certainty']='unknown'
        with self.assertRaises(ValueError):validate_brief(x)
    def test_no_empty_hooks(self):
        x=copy.deepcopy(M);x['editorial']['hooks']=x['editorial']['hooks'][:2]
        with self.assertRaises(ValueError):validate_brief(x)
    def test_scores(self):
        keys=set(policy()['editorial']['weighted'])|set(policy()['editorial']['simple_weights'])
        r=score_subject({k:{'note':3,'why':'fixture'} for k in keys})
        self.assertEqual(r['simple_35'],21);self.assertEqual(r['weighted_100'],60)
    def test_missing_metrics(self):
        r=ratios({'reach':100,'shares':3,'average_watch_s':36,'duration_s':30})
        self.assertEqual(r['watch_relative_pct'],120);self.assertEqual(r['shares_per_reach_pct'],3);self.assertIsNone(r['sends_per_reach_pct'])
    def test_independent_experiment(self):
        self.assertIsNone(experiment('visual_hook','A','B','sends_per_reach_pct')['results'])
    def test_safe_caption(self):
        d=ImageDraw.Draw(Image.new('RGB',(1080,1920)))
        f,lines=text_layout(d,'Une brique pour dire je t’aime ?',755,58,50,2)
        self.assertLessEqual(len(lines),2)
        self.assertTrue(all(d.textlength(x,font=f)<=755 for x in lines))
    def test_checklists_exact(self):
        p=policy()
        self.assertEqual(len(p['qa']['technical']),20)
        self.assertEqual(len(p['qa']['strategic']),27)

    def test_caption_partition_long_ending(self):
        from reel_semantic_planner import align
        text='Voilà le triangle amoureux imaginé par Herriman : un amour impossible, un policier protecteur... et une brique.'
        words=text.split()
        heard=[{'word':w,'start':i*.3,'end':i*.3+.25} for i,w in enumerate(words)]
        rows,_=align([{'text':text}],heard,len(words)*.3)
        captions=rows[0]['captions']
        self.assertEqual(' '.join(c['text'] for c in captions),text)
        d=ImageDraw.Draw(Image.new('RGB',(1080,1920)))
        for c in captions:text_layout(d,c['text'],755,58,50,2)

    def test_reserved_caption_band(self):
        from reel_motion_continuous import text_layout
        d=ImageDraw.Draw(Image.new('RGB',(1080,1920)))
        for t in ('Un policier protecteur... et une brique.','Krazy Kat, une BD où'):
            f,_=text_layout(d,t,755,58,50,2)
            self.assertGreaterEqual(1230-2*int(f.size*1.16)-12,1080)
