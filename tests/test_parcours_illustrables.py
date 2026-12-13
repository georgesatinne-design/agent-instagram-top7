from datetime import datetime,timezone
import unittest
from anecdotes_auto.parcours import analyser
from anecdotes_auto.preuves_persistantes import corroborate
from anecdotes_auto.catalogue import independent_proofs

class ParcoursTests(unittest.TestCase):
    now=datetime(2026,12,12,tzinfo=timezone.utc)

    def source(self,host='www.mnhs.org',year=1950,teacher='Modern Art',denial=''):
        html=f"""<title>Dupont, Albert (1920–2010)</title><p>Cartoonist.</p>
        <p>In {year}, Dupont enrolled in a correspondence course at Drawing Center
        (later renamed the Modern Art Schools) in Example.</p>
        <p>Upon returning from Paris, Dupont stayed in Example. He was {denial}an instructor at the {teacher} Schools, teaching artists.</p>"""
        return list(analyser(html,'https://'+host+'/article',self.now))

    def test_paire_et_relecture(self):
        first=self.source()
        second=self.source('schulzmuseum.org')
        self.assertEqual(len(first),1)
        self.assertIsNone(corroborate(first+second,self.now))
        self.assertIsNone(corroborate(first+self.source('libguides.mnhs.org',1951),self.now))
        self.assertFalse(self.source(teacher='Other Art'))
        self.assertFalse(self.source(denial='not '))
        self.assertFalse(self.source(year=2035))

    def test_preuve_reelle_reproductible_depuis_deux_passages(self):
        a=self.source()[0]
        html="""<title>Albert Dupont Museum</title><p>His first comic strip.</p>
        <h2 class="entry-hd">1950</h2>
        <p>The ad was for Drawing Center, now known as Modern Art Schools, a correspondence school in Paris. Dupont’s parents enrolled him in the correspondence program.</p>
        <p>Upon returning, Dupont settled in Paris. He was soon hired as an instructor at his alma mater, Modern Art Schools.</p>"""
        b=next(analyser(html,'https://schulzmuseum.org/timeline/',self.now))
        result=corroborate([a,b],self.now)
        self.assertTrue(independent_proofs(result))
        result['preuves_independantes'][1]['contexte_bd']='Aucun recoupement'
        self.assertFalse(independent_proofs(result))
