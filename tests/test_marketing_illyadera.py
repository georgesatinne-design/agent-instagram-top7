import unittest
import datetime as dt
from marketing_illyadera import summarize,cta,tags,classify
from marketing_veille import counts
from marketing_experiences import evaluate,assignment,VARIANTS,variant
class MarketingTests(unittest.TestCase):
    def test_missing(self):
        now=dt.datetime(2026,11,28,tzinfo=dt.timezone.utc);r=summarize([],now)
        self.assertEqual(r['status'],'AUCUNE_MESURE_EXPLOITABLE')
        self.assertEqual(r['formats']['ANECDOTE']['cta'],'comment')
    def test_comparable(self):
        now=dt.datetime(2026,11,28,tzinfo=dt.timezone.utc)
        p=[{'id':str(i),'text':'📚 ANECDOTE DU 9e ART','dueAt':'2026-11-24T17:00:00Z','metrics':[{'type':k,'value':v} for k,v in [('reach',1000),('shares',40),('saves',10),('comments',5)]]} for i in range(4)]
        r=summarize(p,now)
        self.assertEqual(r['status'],'MESURES_DISPONIBLES')
        self.assertEqual(r['formats']['ANECDOTE']['cta'],'comment')
        self.assertEqual(r['formats']['ANECDOTE']['medianes_par_portee']['share'],.04)
        self.assertEqual(len(tags('ACTUS').split()),5)
        p[0]['metadata']={'type':'reel'}
        r=summarize(p,now);self.assertEqual(r['formats']['REEL']['echantillon'],1)
        self.assertEqual(r['formats']['ANECDOTE']['echantillon'],3)
        self.assertNotIn('share',r['formats']['ANECDOTE']['medianes_par_portee'])
    def test_experiment(self):
        self.assertEqual(assignment('2026-11-29')==assignment('2026-12-06'),False)
        self.assertEqual(variant(VARIANTS['A']+' 👇'),'A')
        self.assertIsNone(evaluate([('A',.01),('B',.09)])['choix'])
        self.assertEqual(evaluate([('A',.01)]*6+[('B',.03)]*6)['choix'],'B')
    def test_public_headings(self):
        n,f=counts('<nav><h2>Les 10 meilleurs titres manga</h2></nav><h2>Les meilleurs albums de la semaine</h2><h2>Interview avec un auteur de bande dessinée</h2>')
        self.assertEqual(n,2);self.assertEqual(f['selection'],1);self.assertEqual(f['entretien'],1)

    def test_veille_equilibree(self):
        from marketing_veille import balanced_summary
        result=balanced_summary([
            {'etat':'OBSERVE','segment':'manga','titres_analyses':5,'formats_visibles':{'selection':5}},
            {'etat':'OBSERVE','segment':'manga','titres_analyses':40,'formats_visibles':{'selection':0}},
            {'etat':'OBSERVE','segment':'bd','titres_analyses':2,'formats_visibles':{'selection':2}},
            {'etat':'HTTP_403','segment':'comics'}])
        self.assertEqual(result['pages_comparables'],2)
        self.assertEqual(result['segments']['manga']['frequence_moyenne_par_page']['selection'],.5)
        self.assertNotIn('bd',result['segments'])
    def test_alternance_annee_et_pas_de_contamination(self):
        from marketing_experiences import experiment_caption
        a=assignment('2026-12-31');b=assignment('2027-01-07')
        self.assertNotEqual(a,b)
        self.assertEqual(experiment_caption('2026-12-31',{'experience_anecdotes':{'choix':b}}),VARIANTS[a])
    def test_cohortes_et_abonnements(self):
        now=dt.datetime(2026,12,28,tzinfo=dt.timezone.utc)
        posts=[{'id':str(i),'text':'📚 ANECDOTE DU 9e ART','dueAt':'2026-12-20T17:00:00Z',
                'metrics':[{'type':'reach','value':1000},{'type':'follows','value':10}]} for i in range(4)]
        rows=summarize(posts,now)['formats']['ANECDOTE']['cohortes_age']
        self.assertEqual(rows['2_14j']['mediane_abonnements_par_portee'],.01)
        self.assertEqual(rows['2_14j']['effectif_abonnements'],4)
