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

    def test_pagination_restreinte_apres_delai(self):
        from anecdotes_auto.decouverte_structuree import focused_query
        for prop,other in [('P138','P144'),('P144','P138')]:
            q=focused_query(prop)%60
            self.assertIn('p:'+prop,q)
            self.assertNotIn('p:'+other,q)
            self.assertIn('LIMIT 60 OFFSET 60',q)
            self.assertIn('FILTER NOT EXISTS',q)
            self.assertIn('FILTER(REGEX',q)
            self.assertEqual(q.count('{'),q.count('}'))

    def test_indice_non_reproductible_refuse(self):
        row=scan(['Le dessinateur Jules Exemple '+CASES['CREATION']+' en 1954'],A,'page',NOW)[0][0]
        self.assertFalse(valid_fact(dict(row,detail='Phrase ajoutée.')))

    def test_contradiction_tardive_dans_un_lot(self):
        urls=[A,B,'https://www.cbbd.be/fr/test']
        line='Le dessinateur Jules Exemple '+CASES['REFUS']
        sentences=[line+' en 1954','En 1954, '+line,line+' en 1953']
        with tempfile.TemporaryDirectory() as td, patch('anecdotes_auto.decouverte_directe.SOURCES',
                                                       {'points_entree_editoriaux':urls}):
            root=Path(td)
            result=run(session=None,now=NOW,state=root,root=root,
                       fetch_html=lambda u,*_:'<p>'+sentences[urls.index(u)]+'</p>')
            self.assertEqual(result['rejets']['contradiction'],1)
            self.assertEqual(result['nouveaux'],0)

    def test_homonyme_photo(self):
        from anecdotes_auto.recherche_images import _match_candidate,SCENES
        scene=SCENES['franklin-lettres-glickman'][0]
        self.assertFalse(_match_candidate({'meta_text':'Franklin trail mix with cranberries, peanuts'},scene))
        self.assertTrue(_match_candidate({'meta_text':'Franklin, Peanuts character'},scene))

    def test_essai_sans_publication(self):
        workflows=Path(__file__).resolve().parents[1]/'.github'/'workflows'
        guards=[]
        for path in workflows.glob('*.yml'):
            text=path.read_text()
            if "vars.ILLYADERA_PAUSE_PUBLICATION != '1'" in text or 'secrets.BUFFER' in text:
                guards.append(path.stem)
                self.assertIn("    if: false && github.ref == 'refs/heads/main'",text)
                self.assertIn("vars.ILLYADERA_ESSAI_DOCUMENTAIRE != '1'",text)
        self.assertGreaterEqual(len(guards),9)
        pilot=(workflows/'anecdotes_bd_phototheque.yml').read_text()
        self.assertIn('if: false',pilot)
        self.assertIn('contents: read',pilot)
        for token in ('git add','git push','autonomie.pilote','schedule:','push:','contents: write'):
            self.assertNotIn(token,pilot)
        self.assertNotIn('secrets.',pilot)
        self.assertNotIn('--send',pilot)

    def test_piste_rejetee_et_reprise_sur_un_autre_organisme(self):
        from autonomie.memoire import Memory
        from autonomie.recherche import seek_confirmation
        line='Le dessinateur Jules Exemple '+CASES['COLLABORATION']+' en 1954'
        f=scan([line],A,line,NOW)[0][0]
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'autonomie.json'
            m=Memory(path,NOW)
            trace={}
            def search(query):
                return [(A,'Jules Exemple'),(B,'Jules Exemple'),('https://example.com','Jules Exemple')]
            self.assertEqual(seek_confirmation(m,{f['id']:[f]},search,trace),1)
            m.save()
            self.assertEqual(trace['resultats'],3)
            self.assertEqual(sum(trace['rejets'].values()),2)
            self.assertEqual(Memory(path,NOW).ranked_leads('DOCUMENTS'),{B:10})
