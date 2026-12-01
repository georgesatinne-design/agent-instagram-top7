import unittest
from reel_parolier import script,spoken
class ParolierTests(unittest.TestCase):
    def test_story(self):
        story=script('krazykat-brique-amour')
        self.assertEqual(len(story['beats']),6)
        self.assertTrue(story['beats'][0]['text'].startswith('Le savais-tu ?'))
        self.assertIn('brique',story['beats'][-1]['text'])
    def test_unknown_topic(self):
        with self.assertRaises(ValueError):script('unknown')
    def test_names(self):
        self.assertIn('Krézi',spoken('Krazy Kat'))
