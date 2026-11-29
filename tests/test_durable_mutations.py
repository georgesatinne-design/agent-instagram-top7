import datetime as dt
import subprocess
import unittest
from journal_publication import reserve_anecdote,reconcile_anecdotes,push_main

class DurableMutationsTests(unittest.TestCase):
    def setUp(self):
        self.now=dt.datetime(2026,11,29,tzinfo=dt.timezone.utc)
        self.rec={'etat':'EN_ATTENTE','due_at':'2026-12-01T17:00:00Z','texte_public':'📚 ANECDOTE DU 9e ART exemple','revision':'abc'}
        self.registry={'2026-12-01':self.rec}
        self.post={'id':'x','status':'scheduled','dueAt':self.rec['due_at'],'text':self.rec['texte_public'],'metadata':{'type':'post'}}
    def test_creation_lost_response(self):
        reserve_anecdote(self.rec,now=self.now,operation='create')
        with self.assertRaises(RuntimeError):reserve_anecdote(self.rec,now=self.now,operation='create')
        self.assertEqual(reconcile_anecdotes(self.registry,[],self.now),[])
        self.assertTrue(self.rec['intention_envoi'])
        self.assertEqual(reconcile_anecdotes(self.registry,[self.post],self.now)[0]['etat'],'PROGRAMME')
        self.assertEqual(self.rec['id_buffer'],'x')
        self.assertNotIn('intention_envoi',self.rec)
    def test_edit_unknown_media_and_expiry(self):
        self.rec.update(etat='EN_ATTENTE_MAJ',id_buffer='x',ancien_texte_public=self.rec['texte_public'])
        reserve_anecdote(self.rec,now=self.now,operation='edit',identifier='x')
        self.assertEqual(reconcile_anecdotes(self.registry,[self.post],self.now),[])
        self.assertTrue(self.rec['intention_envoi'])
        self.assertEqual(reconcile_anecdotes(self.registry,[],self.now+dt.timedelta(days=4))[0]['etat'],'EXPIRE_INCERTAIN')
    def test_duplicate_exact_refused(self):
        reserve_anecdote(self.rec,now=self.now,operation='create')
        self.assertEqual(reconcile_anecdotes(self.registry,[self.post,dict(self.post,id='other')],self.now),[])
    def test_git_rebase_without_force(self):
        calls=[]
        def git(*args):
            calls.append(args)
            if args[0]=='push' and calls.count(args)==1:raise subprocess.CalledProcessError(1,args)
            if args[0]=='merge-base':raise subprocess.CalledProcessError(1,args)
        push_main(git=git)
        self.assertEqual(calls,[('push','origin','HEAD:main'),('fetch','origin','main'),('merge-base','--is-ancestor','FETCH_HEAD','HEAD'),('rebase','FETCH_HEAD'),('push','origin','HEAD:main')])
    def test_non_divergent_failure(self):
        calls=[]
        def git(*args):
            calls.append(args)
            if args[0]=='push':raise subprocess.CalledProcessError(1,args)
        with self.assertRaises(subprocess.CalledProcessError):push_main(git=git)
        self.assertEqual(len(calls),3)
