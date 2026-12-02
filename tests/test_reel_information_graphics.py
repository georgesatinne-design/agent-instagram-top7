import unittest
from PIL import Image
from reel_information_graphics import validate_graphic,resolve_graphic,emphasis,second_proof
from reel_voice_language import tokens
from reel_film_v2 import annotated_beats,timeline,draw
class InformationGraphicsTests(unittest.TestCase):
    def test_graphic_anchor_and_words(self):
        words=tokens('Voici le prix exact.')
        shot={'move':'hold','graphic':{'kind':'emphasis','anchor':'prix','text':'prix exact','why':'preuve'}}
        validate_graphic(shot,words,0,len(words))
        with self.assertRaises(ValueError):validate_graphic(shot,words,0,1)
        shot['graphic']['text']='prix inventé'
        with self.assertRaises(ValueError):validate_graphic(shot,words,0,len(words))
    def test_measured_reveal_and_proof_unchanged(self):
        g={'kind':'emphasis','anchor':'prix','text':'prix exact','why':'preuve','at':1.}
        im=Image.new('RGB',(1080,1920),'#eee6d4');before=im.tobytes()
        emphasis(im,g,.9);self.assertEqual(im.tobytes(),before)
        emphasis(im,g,1.3);self.assertNotEqual(im.tobytes(),before)
        self.assertEqual(im.crop((0,405,1080,1100)).tobytes(),Image.new('RGB',(1080,695),'#eee6d4').tobytes())
    def test_no_second_proof_before_anchor(self):
        g={'kind':'second_proof','anchor':'suite','why':'révélation','at':1.}
        im=Image.new('RGB',(1080,1920),'white');art=Image.new('RGB',(100,100),'red')
        def fit(im,art,box):im.paste(art.resize((box[2],box[3])),box[:2])
        second_proof(im,art,fit,(80,680,800,400),g,.5)
        self.assertEqual(im.getpixel((100,700)),(255,255,255))
        second_proof(im,art,fit,(80,680,800,400),g,1.4)
        self.assertEqual(im.getpixel((100,700)),(255,0,0))
    def test_annotation_compiles_to_measured_timeline(self):
        b={'regions':{'a':{'asset':'a'}}};s={'role':'hook','text':'Voici le prix exact.','shots':[{'anchor':'start','region':'a','move':'hold','why':'preuve','graphic':{'kind':'emphasis','anchor':'prix','text':'prix exact','why':'preuve'}}]}
        beats=annotated_beats({'beats':[s]});self.assertEqual(beats[0]['visual_events'][0]['kind'],'graphic_0')
        measured={**beats[0],'start':0.,'end':3.,'events':[{'kind':'graphic_0','at':1.2}]}
        clips,_=timeline(b,[measured]);self.assertEqual(clips[0]['graphic']['at'],1.2)
