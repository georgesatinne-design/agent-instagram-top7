import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from PIL import Image
from reel_validation_offline import validate_bundle,sha
from reel_review import verify_timeline
from reel_quality import validate

class OfflineReelTests(unittest.TestCase):
    def timeline(self):
        return {'fps':30,'duration':2,'beats':[{'frames':60,'voice_seconds':1.9,'text':'Une brique',
            'visual_plan':[{'start':0,'end':60}],
            'word_times':[{'word':'Une','start':.1,'end':.4},None]}]}

    def test_alignment_and_artistic_status_distinct(self):
        report=verify_timeline(self.timeline())
        self.assertEqual(report['alignement_acoustique'],'PARTIEL')
        self.assertEqual(report['validation_artistique'],'NON_EFFECTUEE')

    def test_invalid_nonfinite_duration(self):
        t=self.timeline();t['duration']=float('nan')
        with self.assertRaises(ValueError):verify_timeline(t)

    def test_invalid_nonfinite_diagnostics(self):
        with self.assertRaises(ValueError):validate({'longest_black_s':float('nan'),'longest_silence_s':0,'mean_db':-18,'peak_db':-1})

    def test_archive_bundle_and_tamper(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);folder=root/'public_media'/'reels_illyadera'/'test';folder.mkdir(parents=True)
            video=folder/'reel.mp4';video.write_bytes(b'fixture')
            cover=folder/'cover.png';Image.new('RGB',(1080,1920)).save(cover)
            sheet=folder/'review.jpg';Image.new('RGB',(100,100)).save(sheet)
            t=self.timeline();t.update(cover_sha256=sha(cover),thumbnail_offset_ms=200,
                review={'contact_sheet_sha256':sha(sheet)})
            (folder/'montage.json').write_text(json.dumps(t))
            r={'file':str(video.relative_to(root)),'sha256':sha(video),'duration':2,
               'montage':{'cover_sha256':sha(cover),'review':t['review']}}
            scan=Mock(return_value={'etat':'VALIDE'})
            self.assertEqual(validate_bundle(r,root,inspect_av=scan)['etat'],'CONTROLE_TECHNIQUE_ARCHIVE')
            scan.assert_called_once_with(video,2)
            video.write_bytes(b'modified')
            with self.assertRaises(ValueError):validate_bundle(r,root,inspect_av=scan)
            self.assertEqual(scan.call_count,1)
