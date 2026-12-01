import shutil,subprocess,tempfile,unittest
from pathlib import Path
from reel_preview_export import COLOR_FILTER,export_contract
@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'ffmpeg absent')
class RealExportTests(unittest.TestCase):
    def test_real_rec709(self):
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)/'test.mp4'
            subprocess.run(['ffmpeg','-v','error','-y','-f','lavfi','-i','testsrc=s=1080x1920:r=30:d=0.2','-f','lavfi','-i','anullsrc=r=48000:cl=stereo','-t','0.2','-vf',COLOR_FILTER,'-c:v','libx264','-threads','2','-profile:v','high','-color_range','tv','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-c:a','aac','-movflags','+faststart+write_colr',str(out)],check=True,timeout=60)
            self.assertEqual(export_contract(out)['video']['color_transfer'],'bt709')
