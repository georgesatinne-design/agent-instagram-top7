import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from illyadera_covers import retail_candidates,RETAIL_PAGES
from suivi_diffusion import audit_sent_tops

class ContinuityTests(unittest.TestCase):
    def test_retail_exact_not_collector(self):
        ean='9791032723531'
        def get(url,**kw):
            item={'name':"Les Carnets de l'apothicaire T17",'gtin13':ean,'image':'https://cdn.cultura.com/exact.jpg'}
            wrong={**item,'gtin13':'9791032723548','image':'https://cdn.cultura.com/wrong.jpg'}
            return Mock(url=url,content=('<script type="application/ld+json">'+json.dumps([wrong,item])+'</script>').encode())
        rows=list(retail_candidates({'titre':"Les Carnets de l'apothicaire Tome 17",'ean':ean},get))
        self.assertEqual(len(rows),len(RETAIL_PAGES[ean]))
        self.assertTrue(all(x[1].endswith('/exact.jpg') for x in rows))
    def test_receipt_sent_not_assumed(self):
        now=dt.datetime(2026,11,29,tzinfo=dt.timezone.utc)
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'manga_buffer_receipts'/'MANGA_2026-11-15.json';p.parent.mkdir()
            due='2026-11-24T17:00:00Z'
            p.write_text(json.dumps({'edition':p.stem,'statut':'POST_PROGRAMME','id_buffer':'x','date_programmee_utc':due}))
            self.assertEqual(audit_sent_tops(td,[],now)['totaux']['diffusion_non_confirmee'],1)
            live={'id':'x','text':'📚 TOP 7 MANGA','dueAt':due}
            self.assertEqual(audit_sent_tops(td,[live],now)['totaux']['envoye_confirme_par_buffer'],1)
