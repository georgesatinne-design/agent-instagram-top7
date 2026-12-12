import unittest
from reel_review import verify_timeline
from reel_alignment import align_words
class ReviewTests(unittest.TestCase):
    def timeline(self):
        return {'fps':30,'duration':2,'beats':[{'frames':60,'voice_seconds':1.9,'text':'Une brique','visual_plan':[{'start':0,'end':60}],'word_times':[{'word':'Une','start':.1,'end':.4},None]}]}
    def test_timeline(self):
        self.assertEqual(verify_timeline(self.timeline())['words_aligned'],1)
    def test_gap(self):
        t=self.timeline();t['beats'][0]['visual_plan'][0]['start']=1
        with self.assertRaises(ValueError):verify_timeline(t)
    def test_pronunciation(self):
        a=align_words('Krazy Kat',[('Krézi',.1,.4,.9),('Kat',.4,.8,.9)],1,'Krézi Kat')
        self.assertEqual(a[0]['word'],'Krazy')
    def test_srt(self):
        import tempfile
        from pathlib import Path
        from reel_review import sous_titres
        with tempfile.TemporaryDirectory() as dossier:
            info=sous_titres(self.timeline(),Path(dossier))
            self.assertTrue(info['texte_complet'])
            self.assertEqual(info['surlignage'],'PARTIEL')
            self.assertTrue(info['fichier'].endswith('.srt'))
            self.assertIn('00:00:00,000 --> 00:00:01,900\nUne brique',(Path(dossier)/info['fichier']).read_text())
    def test_completer_sans_interpolation(self):
        from reel_alignment import combiner_mesures
        a,b,c=[dict(start=i,end=i+.8) for i in range(3)]
        self.assertEqual(combiner_mesures([a,None,c],[None,b,None]),[a,b,c])
        self.assertIsNone(combiner_mesures([a,None,c],[None,dict(start=.6,end=1),None])[1])
