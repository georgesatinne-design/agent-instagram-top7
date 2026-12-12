import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from anecdotes_auto.catalogue import independent_proofs,read,valid_fact,write
from anecdotes_auto.decouverte_directe import run
from anecdotes_auto.evenements import scan
from anecdotes_auto.preuves_persistantes import corroborate
from anecdotes_auto.decouverte_structuree import scenes_for

NOW=dt.datetime(2026,12,12,tzinfo=dt.timezone.utc)
A='https://www.bnf.fr/fr/exemple'
B='https://www.citebd.org/exemple'
CASES={
    'TRANSFORMATION':'a renommé Orion en Sirius',
    'CREATION':'a dessiné Orion pour la première fois dans Cosmos',
    'TECHNIQUE':'a expérimenté Lithographie dans Cosmos',
    'COLLABORATION':'a collaboré avec Jean Martin sur Cosmos',
    'REFUS':'a refusé Orion de Jean Martin',
    'PARUTION':'a publié en feuilleton pour la première fois Orion dans Cosmos',
    'INFLUENCE':'s’est inspiré de Orion pour Cosmos',
    'ARCHIVES':'a retrouvé Orion dans Archives Nationales',
    'CORRESPONDANCE':'a écrit à Jean Martin au sujet de Cosmos',
}

class Evenements(unittest.TestCase):
    def test_toutes_categories_et_contradictions(self):
        for kind,action in CASES.items():
            with self.subTest(kind=kind):
                line='Le dessinateur Jules Exemple '+action
                def collect(text,url=B):
                    return scan([text],url,url+text,NOW)[0]
                first=collect(line+' en 1954',A)[0]
                second=collect('En 1954, '+line)[0]
                self.assertEqual(first['preuve_structuree']['propriete'],kind)
                self.assertTrue(valid_fact(first))
                self.assertEqual(collect(line+' en 2050'),[])
                self.assertEqual(collect(line.replace('Jules','Jamais Jules')+' en 1954'),[])
                self.assertFalse(corroborate([first,collect(line+' en 1955')[0]],NOW))
                self.assertFalse(corroborate([first,collect(line+' en 1954')[0]],NOW))
                pair=corroborate([first,second],NOW)
                self.assertTrue(independent_proofs(pair))
                self.assertEqual(len(scenes_for(pair)),3)
                self.assertTrue(all(p['extrait'] for p in pair['preuves_independantes']))

    def test_deux_cycles_et_sans_promotion_commerciale(self):
        with tempfile.TemporaryDirectory() as tmp, patch('anecdotes_auto.decouverte_directe.SOURCES',{}):
            root=Path(tmp)
            def cycle(url,line,hours):
                write(root/'pistes_editoriales.json',{'pistes':[{'url':url}]})
                return run(session=None,now=NOW+dt.timedelta(hours=hours),state=root,root=root,
                           fetch_html=lambda *_:'<main><p>'+line+'.</p></main>')
            line='Le dessinateur Jules Exemple '+CASES['COLLABORATION']
            self.assertEqual(cycle(A,line+' en 1954',0)['pistes_a_recouper'],1)
            self.assertFalse((root/'decouvertes.json').exists())
            result=cycle(B,'En 1954, '+line,8)
            self.assertEqual(result['nouveaux'],1)
            self.assertEqual(read(root/'preuves_directes_candidates.json',{}),{})
            self.assertFalse(scan(['Prix de vente Orion ISBN 1954'],A,'page',NOW)[0])

    def test_notice_avec_initiale_et_annee_unique(self):
        from anecdotes_auto.decouverte_directe import sentences
        line='Letters (May 3, 1954) written by cartoonist Jules M. Exemple to cartoonist Paul Martin'
        page='<article><p>'+line+'.</p></article>'
        rows,trace=scan(sentences(page),A,page,NOW)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['preuve_structuree']['subject_label'],'Jules M. Exemple')
        self.assertFalse(scan([line.replace('1954','1954 and 1956')],A,page,NOW)[0])
        self.assertFalse(scan([line.replace('written','not written')],A,page,NOW)[0])
        self.assertFalse(scan([line.replace('cartoonist','artist')],A,page,NOW)[0])
        other='In 1954, cartoonist Jules M. Exemple wrote to cartoonist Paul Martin'
        second=scan([other],B,other,NOW)[0][0]
        self.assertTrue(independent_proofs(corroborate(rows+[second],NOW)))
        self.assertIsNone(corroborate(rows+[dict(second,url_source=A)],NOW))
        self.assertIsNone(corroborate(rows+scan([other.replace('1954','1953')],B,other,NOW)[0],NOW))
