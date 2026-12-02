import hashlib,json,tempfile,unittest
from pathlib import Path
from reel_batch_delivery_gate import inspect
class DeliveryGateTests(unittest.TestCase):
    def test_empty_workflow_is_not_delivery(self):
        with tempfile.TemporaryDirectory() as td:
            out=Path(td);(out/'batch_report.json').write_text('{"results":[]}')
            self.assertEqual(inspect(out)['status'],'NO_VERIFIED_DELIVERY')
    def test_verified_receipts_and_corruption(self):
        with tempfile.TemporaryDirectory() as td:
            out=Path(td);p=out/'subject';p.mkdir()
            movie=p/'film_studio_v11.mp4';movie.write_bytes(b'fixture')
            d={'sha256':hashlib.sha256(b'fixture').hexdigest(),'publication_allowed':False}
            for name in ('delivery.json','render_receipt.json'):(p/name).write_text(json.dumps(d))
            self.assertEqual(inspect(out)['status'],'PREVIEWS_AVAILABLE')
            movie.write_bytes(b'corrupt')
            self.assertEqual(inspect(out)['status'],'NO_VERIFIED_DELIVERY')
    def test_no_receipt_means_no_delivery(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'subject';p.mkdir();(p/'film_studio_v11.mp4').write_bytes(b'fixture')
            self.assertEqual(inspect(p.parent)['status'],'NO_VERIFIED_DELIVERY')
