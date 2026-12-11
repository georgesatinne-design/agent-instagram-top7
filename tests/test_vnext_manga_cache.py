import datetime as dt
import unittest
from manga_qualite import auditer

class MangaCacheTests(unittest.TestCase):
    def fixture(self):
        data={'titres':[{'ean':str(i),'rang':i,'rang_general_livres':i*10} for i in range(1,8)]}
        proof={'titres_anterieurs_sans_preuve_genre':[{'ean':'9782080490896','rang_general_livres':2,'titre_article':'Example Tome 1'}]}
        return data,proof

    def test_cache_read_does_not_extend_freshness(self):
        data,proof=self.fixture()
        stamp=(dt.date.today()-dt.timedelta(days=60)).isoformat()
        old={'9782080490896':{'statut':'NON_MANGA','verifie_le':stamp,'raison':'notice'}}
        def forbidden(row): raise AssertionError('Cache frais')
        _,_,cache=auditer(data,proof,cache=old,resolver=forbidden)
        self.assertEqual(cache['9782080490896']['verifie_le'],stamp)

    def test_conflicting_current_category_rechecks_cache(self):
        data,proof=self.fixture()
        proof['bede_lignes']=[{'alt':'Example Tome 1','cover_url':'https://cdn.bede.fr/media/manga/example.jpg'}]
        old={'9782080490896':{'statut':'NON_MANGA','verifie_le':dt.date.today().isoformat(),'raison':'ancienne notice'}}
        calls=[]
        def resolve(row):
            calls.append(row['ean'])
            return {'statut':'MANGA','raison':'nouvelle notice'}
        data,_,cache=auditer(data,proof,cache=old,resolver=resolve)
        self.assertEqual(calls,['9782080490896'])
        self.assertEqual(data['titres'][0]['ean'],'9782080490896')
        self.assertEqual(cache['9782080490896']['statut'],'MANGA')

    def test_catalog_conflicts_are_not_hidden(self):
        from manga_qualite import catalog_status
        for statuses in [('MANGA','NON_MANGA','INCERTAIN'), ('NON_MANGA','INCERTAIN','MANGA')]:
            with self.subTest(statuses=statuses):
                resolvers=[lambda ean,s=s: {'statut':s} for s in statuses]
                result=catalog_status({'ean':'9782080490896'},google=resolvers[0],bnf=resolvers[1],openlibrary=resolvers[2])
                self.assertEqual(result['statut'],'INCERTAIN')
