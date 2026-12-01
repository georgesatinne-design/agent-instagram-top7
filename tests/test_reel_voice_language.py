import unittest
from reel_voice_language import tokens
from reel_semantic_planner import align
class VoiceLanguageTests(unittest.TestCase):
    def test_years(self):
        for numeric,spoken in [('1889','mille huit cent quatre-vingt-neuf'),('1895','mille huit cent quatre-vingt-quinze'),('2000','deux mille'),('2026','deux mille vingt-six')]:
            self.assertEqual(tokens(numeric+'.'),tokens(spoken))
        self.assertNotEqual(tokens('1889'),tokens('1895'))
        self.assertNotEqual(tokens('Fenouillard'),tokens('Grenouillard'))
    def test_real_date_alignment_keeps_written_form(self):
        text='En 1889 le récit commence.'
        heard=[{'word':w,'start':i*.5,'end':i*.5+.4} for i,w in enumerate(['En','mille','huit','cent','quatre','vingt','neuf','le','récit','commence'])]
        rows,c=align([{'text':text}],heard,5)
        self.assertEqual(c,1)
        self.assertEqual(' '.join(x['text'] for x in rows[0]['captions']),text)
    def test_recognized_digits_do_not_split_same_timestamp(self):
        words=['En','mille','huit','cent','quatre','vingt','neuf','le','récit','commence']
        heard=[{'word':w,'start':i*.5,'end':i*.5+.4} for i,w in enumerate(['En','1889','le','récit','commence'])]
        rows,c=align([{'text':' '.join(words)}],heard,2.5)
        self.assertEqual(c,1)
        times=[x['start'] for x in rows[0]['captions']]
        self.assertEqual(times,sorted(set(times)))
