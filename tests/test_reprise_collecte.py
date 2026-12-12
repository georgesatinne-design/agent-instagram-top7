import unittest
from anecdotes_auto.decouverte import documentary_link, saved_leads
from anecdotes_auto.preuves_persistantes import load_pending
from test_decouverte_structuree import fact_from_row, row, HTML, NOW


class Collecte(unittest.TestCase):
    def test_notices(self):
        base='https://www.bnf.fr/'
        self.assertEqual(documentary_link(base,'/notice?utm_source=x&id=A%2FB&lang=fr#titre'),
                         base+'notice?id=A%2FB&lang=fr')
        for href in ['https://[',None,{},'#x','https://user@www.bnf.fr/test']:
            self.assertFalse(documentary_link(base,href))
        self.assertEqual(saved_leads({'pistes':[{}, {'url':base,'priorite':[]}]}),
                         [{'url':base,'priorite':0}])

    def test_preuve_incomplete(self):
        f=fact_from_row(row(),HTML,NOW)
        del f['empreinte_page_sha256']
        self.assertFalse(load_pending({f['id']:[f]},NOW))

    def test_resultat_prix_documente(self):
        from actus_9e_art.collecte import article
        import datetime as dt
        html="""<main><h1>La revue Exemple, Prix des Illustrateurs de la revue BD</h1>
        <div class="post_commentbox"><span>11 décembre 2026</span></div>
        <div class="single_page_content"><p>Exemple vient de recevoir le prix des Illustrateurs 2026 de la meilleure revue ou site sur la BD.</p></div></main>"""
        url='https://www.actuabd.com/Exemple'
        item=article(html,url)
        self.assertEqual(item['date'],'2026-12-11')
        self.assertIn('prix des Illustrateurs 2026',item['title'])
        self.assertIsNone(article(html,url,dt.date(2026,12,10)))
        self.assertIsNone(article(html.replace('Exemple vient','Autre vient'),url))

    def test_resume_tronque(self):
        from actus_9e_art.editorial import rewrite_brief
        self.assertIsNone(rewrite_brief('Exposition à Paris',
            "La ville de Paris annonce une exposition sur les auteurs de la série (…).",[]))

    def test_createur_actif_contradiction(self):
        from anecdotes_auto.decouverte_directe import extract
        url='https://www.bnf.fr/fr/test'
        html="""<main><p>Le personnage de bande dessinée Héros Exemple doit son nom à Modèle Exemple.</p>
        <p>Auteur Exemple a créé Héros Exemple.</p>
        <p>Héros Exemple est apparu pour la première fois en 1950.</p></main>"""
        self.assertEqual(len(extract(html,url,NOW)),1)
        self.assertFalse(extract(html.replace('</main>','<p>Héros Exemple a été créé par Autre Auteur.</p></main>'),url,NOW))

    def test_archive_pertinente_et_unique(self):
        from actus_9e_art.illustrations import verified_archive
        from image_policy import caption_free
        self.assertFalse(caption_free({'licence':'Droits non renseignés'}))
        item={'title':'Lucky Luke','url':'https://www.actuabd.com/test','body':'Morris et René Goscinny'}
        seen=set()
        self.assertTrue(verified_archive(item,seen))
        self.assertIsNone(verified_archive(item,seen))
        self.assertIsNone(verified_archive(dict(item,body='Morris'),set()))

    def test_recherche_bornee(self):
        from unittest.mock import patch
        from actus_9e_art import web_images as web
        rows=[('https://example.org/a','Sans rapport')]+[
            ('https://example.org/'+str(i),'Lucky Luke') for i in range(20)]
        with patch.object(web,'search_pages',return_value=rows),patch.object(web,'fetch_public',return_value='') as fetch:
            list(web.web_candidates({'url':'https://example.org/news'},None,['Lucky Luke']))
            self.assertEqual(fetch.call_count,10)
            self.assertNotIn('https://example.org/a',[c.args[1] for c in fetch.call_args_list])

    def test_exception_source_principale_seulement(self):
        from image_policy import caption_free
        from actus_9e_art.illustrations import source_candidates
        item={'title':'La revue Exemple, Prix des Illustrateurs','url':'https://www.actuabd.com/test'}
        html='<h1>Titre complet</h1><div class="single_page_content"><img alt="Titre complet" src="/IMG/jpg/une.jpg"></div>'
        record=next(source_candidates(html,item))
        self.assertTrue(caption_free(record))
        self.assertFalse(record['droits_verifies'])
        self.assertFalse(caption_free(dict(record,notice='https://www.actuabd.com/autre')))
        self.assertFalse(caption_free(dict(record,licence_url='https://example.com')))
        self.assertFalse(caption_free(dict(record,image_url='https://example.com/a.jpg')))
        self.assertEqual(list(source_candidates(html.replace('alt="Titre complet"','alt="Autre"'),item)),[])

    def test_quota_date_http(self):
        from reseau_illyadera import retry_at
        self.assertEqual(retry_at('Thu, 01 Jan 1970 00:01:00 GMT',10),61)
        self.assertEqual(retry_at('50',10),61)
        for value in (None,'abc','-8','Thu, 01 Jan 1970 00:00:01 GMT'):
            self.assertIsNone(retry_at(value,10))

    def test_index_incomplet(self):
        for key in ('ref','creator','itemLabel','prop'):
            for corrupt in ('texte',{'value':[]},None):
                self.assertIsNone(fact_from_row(dict(row(),**{key:corrupt}),HTML,NOW))

    def test_dedoublonner_origines(self):
        from anecdotes_auto.catalogue import verified_relations
        a=fact_from_row(row(),HTML,NOW)
        b=dict(a,id='direct-test',preuve_structuree=dict(a['preuve_structuree'],premiere_annee=1950))
        self.assertEqual(list(verified_relations([a,b])),[b])
        self.assertEqual(list(verified_relations([b,a])),[b])
        self.assertEqual(list(verified_relations([b,a],{a['id']})),[a])
        b['preuve_structuree']['creator_label']='Autre Auteur'
        self.assertEqual(list(verified_relations([a,b])),[])

    def test_recadrage_portrait(self):
        from anecdotes_auto.visuels import _crop
        from PIL import Image
        im=Image.new('RGB',(100,200),'black')
        im.paste('white',(0,0,100,30))
        self.assertEqual(_crop(im,100,60,centering=(.5,0)).getpixel((50,15)),(255,255,255))
