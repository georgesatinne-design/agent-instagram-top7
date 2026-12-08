import datetime as dt
import hashlib
import tempfile
import unittest
from pathlib import Path
from PIL import Image
from anecdotes_auto.catalogue import bank,write,read,fingerprint
from anecdotes_auto.stock_transfer import export_bundle,import_bundle,BOOK
from anecdotes_auto.run import editorial_eligible

NOW=dt.datetime(2026,12,8,8,tzinfo=dt.timezone.utc)

class StockTransferTests(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup)
        self.root=Path(td.name);self.state=self.root/'source';self.dest=self.root/'dest';self.bundle=self.root/'bundle'
        self.fact=next(f for f in bank() if editorial_eligible(f))
        self.facts=[self.fact]
        rows=[]
        for i,page in enumerate((1,3,4)):
            p=self.state/'images_recherche_v7'/f'image{i}.jpg'
            p.parent.mkdir(parents=True,exist_ok=True)
            Image.new('RGB',(400,400),(i*70,30,50)).save(p,'JPEG')
            proof={'fact_id':self.fact['id'],'page':page,'pertinence':'Source du sujet',
                'url_commons':f'https://example.org/{i}','licence':'CC0 1.0',
                'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
            write(p.with_suffix('.json'),proof)
            rows.append({'fichier':p.relative_to(self.state).as_posix(),'preuve':proof})
        self.record={'statut':'PRET','date_controle':NOW.isoformat(),
                     'empreinte_fait':fingerprint(self.fact),'medias':rows}
        write(self.state/BOOK,{self.fact['id']:self.record})
    def export(self):
        return export_bundle(self.bundle,state=self.state,now=NOW,facts=self.facts)
    def restore(self,now=NOW):
        return import_bundle(self.bundle,state=self.dest,now=now,facts=self.facts)
    def test_roundtrip(self):
        self.assertEqual(self.export()['exportes'],1)
        self.assertEqual(self.restore()['importes'],1)
        self.assertEqual(read(self.dest/BOOK)[self.fact['id']],self.record)
        self.assertFalse((self.dest/'programmes.json').exists())
    def test_reserved_subject_is_not_imported(self):
        self.export()
        write(self.dest/'programmes.json',{'2026-12-09':{'etat':'PROGRAMME','fact_id':self.fact['id']}})
        self.assertEqual(self.restore()['importes'],0)
        self.assertFalse((self.dest/BOOK).exists())
    def test_modified_bytes_rejected(self):
        self.export()
        (self.bundle/self.record['medias'][0]['fichier']).write_bytes(b'changed')
        self.assertEqual(self.restore()['refuses'],1)
    def test_expired_record_rejected(self):
        self.export()
        self.assertEqual(self.restore(NOW+dt.timedelta(days=40))['refuses'],1)
    def test_path_escape_rejected(self):
        self.export()
        record=read(self.bundle/BOOK);record[self.fact['id']]['medias'][0]['fichier']='../outside.jpg'
        write(self.bundle/BOOK,record)
        self.assertEqual(self.restore()['refuses'],1)
    def test_existing_media_not_overwritten(self):
        self.export()
        path=self.dest/self.record['medias'][0]['fichier']
        path.parent.mkdir(parents=True);path.write_bytes(b'local')
        self.assertEqual(self.restore()['refuses'],1)
        self.assertEqual(path.read_bytes(),b'local')

    def test_failed_attempt_carries_without_media_or_ready_claim(self):
        failed={'statut':'INDISPONIBLE','date_controle':NOW.isoformat(),'echecs':2,
                'empreinte_fait':fingerprint(self.fact),'raison':'untrusted text'}
        write(self.state/BOOK,{self.fact['id']:failed})
        self.assertEqual(self.export()['tentatives_exportees'],1)
        result=self.restore()
        self.assertEqual(result['importes'],0)
        self.assertEqual(result['tentatives_importees'],1)
        saved=read(self.dest/BOOK)[self.fact['id']]
        self.assertEqual(saved['statut'],'INDISPONIBLE')
        self.assertNotIn('raison',saved)
        self.assertNotIn('medias',saved)

    def test_old_failure_does_not_override_ready_record(self):
        failed={'statut':'A_REPORTER','date_controle':NOW.isoformat(),'echecs':0,
                'empreinte_fait':fingerprint(self.fact)}
        write(self.state/BOOK,{self.fact['id']:failed})
        self.export()
        write(self.dest/BOOK,{self.fact['id']:self.record})
        self.assertEqual(self.restore()['tentatives_importees'],0)
        self.assertEqual(read(self.dest/BOOK)[self.fact['id']]['statut'],'PRET')

    def test_failure_for_changed_fact_is_discarded(self):
        failed={'statut':'INDISPONIBLE','date_controle':NOW.isoformat(),'echecs':1,
                'empreinte_fait':'0'*64}
        write(self.state/BOOK,{self.fact['id']:failed})
        self.assertEqual(self.export()['tentatives_exportees'],0)

    def test_expired_failure_does_not_block_research(self):
        failed={'statut':'INDISPONIBLE','date_controle':NOW.isoformat(),'echecs':1,
                'empreinte_fait':fingerprint(self.fact)}
        write(self.state/BOOK,{self.fact['id']:failed})
        self.export()
        self.assertEqual(self.restore(NOW+dt.timedelta(days=8))['tentatives_importees'],0)
