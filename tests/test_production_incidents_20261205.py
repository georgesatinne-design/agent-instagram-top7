"""Regression coverage for the December 5 incidents; no mutation or invented rank."""
import unittest
from unittest.mock import patch
from test_manga_sources_hebdo import article,KNOWN
from manga_sources_hebdo import parse_top200,EvidenceError
from anecdotes_auto.buffer import Buffer,BufferError
class IncidentTests(unittest.TestCase):
    def test_ean_in_microdata_is_recovered(self):
        ean=KNOWN[0][1]
        html=article().replace('Scannez le code barre '+ean,'Scannez le code barre <meta itemprop="isbn" content="'+ean+'">')
        rows=parse_top200(html)
        self.assertEqual(len(rows),200);self.assertEqual(rows[2]['ean'],ean)
    def test_spaced_isbn_is_recovered(self):
        ean=KNOWN[0][1]
        rows=parse_top200(article().replace(ean,ean[:3]+'-'+ean[3:7]+' '+ean[7:]))
        self.assertEqual(rows[2]['ean'],ean)
    def test_short_title_keeps_true_general_ranks(self):
        html=article().replace('<h2>Roman numéro 24</h2>','<h2>Je</h2>')
        rows=parse_top200(html)
        self.assertEqual(len(rows),200)
        self.assertEqual(rows[23]['titre_article'],'Je')
        self.assertEqual(rows[23]['rang_general'],24)
        self.assertEqual(rows[33]['ean'],KNOWN[2][1])
    def test_199_not_claimed_complete(self):
        with self.assertRaises(EvidenceError):parse_top200(article(size=199))
    def test_conflicting_card_identifiers_refused(self):
        ean=KNOWN[0][1]
        with self.assertRaises(EvidenceError):parse_top200(article().replace(ean,ean+' '+KNOWN[1][1]))
    def test_buffer_complete_pagination(self):
        b=Buffer(api_key='fixture',channel_id='c',organization_id='o')
        node=lambda x:{'id':x,'text':'post','status':'scheduled','channelId':'c','dueAt':'2026-12-10T17:00:00Z'}
        responses=[{'posts':{'edges':[{'node':node('a')}],'pageInfo':{'hasNextPage':True,'endCursor':'cursor'}}},{'posts':{'edges':[{'node':node('b')}],'pageInfo':{'hasNextPage':False}}}]
        with patch.object(b,'call',side_effect=responses) as call:
            self.assertEqual({x['id'] for x in b.list_scheduled()},{'a','b'})
            self.assertIn('first: 40',call.call_args_list[0].args[0])
            self.assertEqual(call.call_args_list[1].args[1]['cursor'],'cursor')
    def test_buffer_repeated_cursor_blocks(self):
        b=Buffer(api_key='fixture',channel_id='c',organization_id='o')
        with patch.object(b,'call',return_value={'posts':{'edges':[],'pageInfo':{'hasNextPage':True,'endCursor':'same'}}}):
            with self.assertRaises(BufferError):b.list_scheduled()

class RealIncidentTests(unittest.TestCase):
    def test_long_manga_audit_is_bounded_not_aborted(self):
        from manga_qualite import auditer
        from unittest.mock import Mock
        candidates=[{'rang':i,'rang_general_livres':r,'ean':str(9780000000000+i),'titre':'Manga '+str(i)} for i,r in enumerate((3,16,22,53,78,132,180),1)]
        known={x['rang_general_livres'] for x in candidates}
        unknown=[{'rang_general_livres':r,'ean':str(9790000000000+r),'titre_article':'Livre '+str(r)} for r in range(1,180) if r not in known]
        resolve=Mock(return_value={'statut':'NON_MANGA','raison':'fixture'})
        data,proofs,cache=auditer({'titres':candidates},{'titres_anterieurs_sans_preuve_genre':unknown},resolver=resolve,limite_en_ligne=10)
        self.assertEqual(resolve.call_count,10)
        self.assertEqual(len(proofs['audit_genre']['details']),173)
        self.assertEqual(proofs['audit_genre']['non_mangas_confirmes'],10)
        self.assertEqual(len(proofs['audit_genre']['indetermines']),163)
        self.assertEqual(data['certification'],'A_VERIFIER')
    def test_exact_publisher_identity_not_other_volume(self):
        from illyadera_covers import identify_missing_isbn,isbn13
        title='Le Grimoire d’Elfie T7 : La Rivière aux étoiles'
        self.assertEqual(isbn13(identify_missing_isbn({'titre':title})),'9782382333709')
        self.assertEqual(isbn13(identify_missing_isbn({'titre':title.replace('T7','T6')})),'')
        self.assertEqual(isbn13(identify_missing_isbn({'titre':title+' collector'})),'')

    def test_isbn_confirmed_subtitle_recovered_as_series_volume(self):
        from manga_qualite import auditer
        candidates=[{'rang':i,'rang_general_livres':r,'ean':str(9780000000000+i),'titre':'Manga '+str(i)} for i,r in enumerate((3,16,22,53,78,132,180),1)]
        book={'rang_general_livres':100,'ean':'9782723488525','titre_article':'Romance Dawn'}
        data,proofs,cache=auditer({'titres':candidates},{'titres_anterieurs_sans_preuve_genre':[book]},resolver=lambda b:{'statut':'MANGA','raison':'fixture ISBN exact'})
        recovered=next(b for b in data['titres'] if b['ean']==book['ean'])
        self.assertEqual(recovered['titre'],'One Piece Tome 1')
        self.assertEqual(proofs['audit_genre']['mangas_possiblement_omis'][0]['titre_article'],'Romance Dawn')
