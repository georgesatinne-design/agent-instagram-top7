import unittest
from PIL import Image
from reel_editorial import universe,phrase_units,speech_settings,build
from reel_studio import frame
class ReelEditorialTests(unittest.TestCase):
    def test_universes(self):
        for theme in ('MANGA','COMICS','BD'):
            self.assertEqual(universe({'theme':theme}),theme)
    def test_exact_words(self):
        text="Dans cette bande dessinée, le personnage découvre une surprise. Puis il revient."
        self.assertEqual(' '.join(phrase_units(text,6)),text)
    def test_voice_varies_by_role(self):
        self.assertLess(speech_settings('La révélation.',2)['length_scale'],speech_settings('Tu le savais ?',5)['length_scale'])
    def test_fact_preserved(self):
        fact={'id':'demo','hook':'Tu savais cela ?'}
        story={'hook':'Tu savais cela ?','revelation':'Le livre est paru en 1938.','contexte':'Le premier auteur signe le dessin.','detail':'Une seconde édition paraît ensuite.','question':'Tu le savais ?'}
        self.assertEqual(build(fact,story)[1],story['revelation'])
    def test_distinct_animations(self):
        art=Image.new('RGB',(800,900),'#b0a090')
        b={'scene':1,'variant':0,'text':'Une histoire étonnante.'}
        results=[frame({**b,'universe':u},art,25,60,.2).tobytes() for u in ('BD','MANGA','COMICS')]
        self.assertEqual(len(set(results)),3)
