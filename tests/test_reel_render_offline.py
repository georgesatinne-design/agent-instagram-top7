import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from reel_render_offline import archived_input,generate

class RenderOfflineTests(unittest.TestCase):
    def test_archived_input_is_real(self):
        with patch('reels_illyadera.REG',Path('/nonexistent/registry.json')):
            files,fact=archived_input()
        self.assertEqual(len(files),5)
        self.assertEqual(fact['id'],'krazykat-brique-amour')
        self.assertTrue(all(f.is_file() for f in files))
    def test_output_cannot_overwrite_public_media(self):
        with patch('reel_render_offline.load_voice') as voice:
            with self.assertRaises(ValueError):generate('public_media/reels_illyadera')
            voice.assert_not_called()
