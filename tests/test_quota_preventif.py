import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from autonomie.quota_buffer import Guichet,Local,Blocage,decoder

class Quota(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.store=Local(Path(td.name)/'etat.json')
        self.store.creer_simulation()
    def test_sans_compteur_et_corruption(self):
        for bad in (b'',b'{}',b'{"sha256":"invalide"}'):
            with self.assertRaises(Blocage):decoder(bad)
        with self.assertRaises(Blocage):Guichet(Local(self.store.path.parent/'absent')).tenter('BD','file','q',self.fail)
        with patch.object(self.store,'publier',side_effect=OSError):
            with self.assertRaises(OSError):Guichet(self.store).tenter('BD','file','q',self.fail)
    def test_interruption(self):
        with self.assertRaises(KeyboardInterrupt):
            Guichet(self.store).tenter('BD','creer','a',lambda:(_ for _ in ()).throw(KeyboardInterrupt()),creneau='jour')
        with self.assertRaises(Blocage):Guichet(self.store).tenter('STORY','file','q',self.fail)
    def test_concurrence(self):
        barrier=Barrier(2)
        def run(agent):
            barrier.wait()
            try:return Guichet(self.store).tenter(agent,'creer',agent,lambda:(200,{},True),creneau='jour')
            except Blocage:return False
        with ThreadPoolExecutor(2) as pool:self.assertEqual(sum(pool.map(run,['BD','MANGA'])),1)
        self.assertEqual(len(self.store.lire()[0]['journal']),1)
    def test_429(self):
        for i,(header,fin) in enumerate([(None,87400),('err',87400),('4',1005),('876672',877673),
                ('Thu, 01 Jan 1970 01:00:00 GMT',3601)]):
            store=Local(self.store.path.parent/f'{i}.json')
            store.creer_simulation()
            Guichet(store).tenter('BD','file','q',lambda:(429,{'Retry-After':header},None),now=1000)
            self.assertEqual(store.lire()[0]['suspension'],fin)
            with self.assertRaises(Blocage):Guichet(store).tenter('MANGA','sonde','q',self.fail,now=fin-1)
            with self.assertRaises(Blocage):Guichet(store).tenter('MANGA','file','q',self.fail,now=fin)
            Guichet(store).tenter('SUPERVISION','sonde','q',lambda:(200,{},None),now=fin)
            with self.assertRaises(Blocage):Guichet(store).tenter('BD','file','q',self.fail,now=fin+1)
    def test_trois_fenetres(self):
        for k,window in [('15m',900),('24h',86400),('30d',2592000)]:
            s=Local(self.store.path.parent/k)
            s.creer_simulation()
            g=Guichet(s,limits={k:101 if k=='30d' else 1})
            g.tenter('BD','reconcilier','q',lambda:(200,{},True),now=1)
            with self.assertRaisesRegex(Blocage,'LIMITE_'+k):g.tenter('BD','reconcilier','q',self.fail,now=window)
            g.tenter('BD','reconcilier','q',lambda:(200,{},True),now=window+1)
    def test_perte_mutation_et_cache(self):
        g=Guichet(self.store)
        g.tenter('BD','file','q',lambda:(200,{},['a']),now=10,ttl=20)
        self.assertEqual(g.tenter('REEL','file','q',self.fail,now=15,ttl=20),['a'])
        def perte():raise ConnectionError()
        with self.assertRaises(ConnectionError):g.tenter('BD','creer','x',perte,creneau='j',now=16)
        with self.assertRaises(Blocage):g.tenter('MANGA','creer','y',self.fail,creneau='j',now=25)
        self.assertEqual(len(self.store.lire()[0]['journal']),2)
    def test_externe_et_politique(self):
        g=Guichet(self.store)
        g.tenter('BD','file','x',lambda:(200,{'RateLimit':'"30d"; r=100; t=60',
            'RateLimit-Policy':'"15m"; q=2; w=900'},True),now=1)
        with self.assertRaisesRegex(Blocage,'30d'):g.tenter('REEL','controle','q',self.fail,now=20)
        g.tenter('BD','page','2',lambda:(200,{},True),now=62)
        with self.assertRaisesRegex(Blocage,'15m'):g.tenter('BD','page','3',self.fail,now=63)
    def test_seuils(self):
        for left,reason in [(400,'ECONOMIE'),(200,'CRITIQUE'),(100,'LIMITE_30d')]:
            s=Local(self.store.path.parent/str(left))
            s.creer_simulation()
            g=Guichet(s)
            g.tenter('BD','file','q',lambda:(200,{'RateLimit':f'"30d"; r={left}; t=1000'},True))
            with self.assertRaisesRegex(Blocage,reason):g.tenter('MARKETING','statistiques','q',self.fail)
