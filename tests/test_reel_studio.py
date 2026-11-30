import unittest, tempfile, wave, array
from pathlib import Path
from PIL import Image
from reel_studio import phrase_groups,script_beats,frame,audio_track,FPS
class StudioTests(unittest.TestCase):
    def test_phrase_groups_preserve_words(self):
        text="Et si une brique était une déclaration d’amour ? Voilà le détail."
        self.assertEqual(' '.join(phrase_groups(text)),text)
    def test_motion_and_safe_size(self):
        art=Image.new('RGB',(900,1000),'white')
        from PIL import ImageDraw
        ImageDraw.Draw(art).rectangle((300,100,650,800),fill='black')
        b={'scene':1,'variant':0,'text':'Une déclaration d’amour ?'}
        first=frame(b,art,0,60,0)
        last=frame(b,art,59,60,0.5)
        self.assertEqual(first.size,(720,1280))
        self.assertNotEqual(first.tobytes(),last.tobytes())
    def test_audio_exact_duration(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'a.wav';out=Path(td)/'mix.wav'
            with wave.open(str(p),'wb') as f:
                f.setnchannels(1);f.setsampwidth(2);f.setframerate(48000);f.writeframes(array.array('h',[500]*24000).tobytes())
            audio_track([{'scene':1,'frames':30}],[p],out)
            with wave.open(str(out),'rb') as f:self.assertEqual(f.getnframes(),48000)
