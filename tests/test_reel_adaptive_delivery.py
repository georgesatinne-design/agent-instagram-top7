import hashlib,json,tempfile,unittest
from pathlib import Path
from reel_batch_delivery_gate import inspect
class AdaptiveDeliveryTests(unittest.TestCase):
    def test_rejected_film_does_not_count(self):
        with tempfile.TemporaryDirectory() as td:
            out=Path(td);p=out/'subject';p.mkdir()
            (p/'film_studio_v11.mp4').write_bytes(b'test')
            d={'sha256':hashlib.sha256(b'test').hexdigest(),'publication_allowed':False,'engine':'adaptive-documentary-v18'}
            for name in ('delivery.json','render_receipt.json'):(p/name).write_text(json.dumps(d))
            self.assertEqual(inspect(out)['status'],'NO_VERIFIED_DELIVERY')
            (p/'review_receipt.json').write_text(json.dumps({**d,'verdict':'REVISE','defects':[{'beat':0}]}))
            self.assertEqual(inspect(out)['status'],'NO_VERIFIED_DELIVERY')
            (p/'review_receipt.json').write_text(json.dumps({**d,'verdict':'READY_FOR_HUMAN_REVIEW','defects':[]}))
            self.assertEqual(inspect(out)['status'],'PREVIEWS_AVAILABLE')
