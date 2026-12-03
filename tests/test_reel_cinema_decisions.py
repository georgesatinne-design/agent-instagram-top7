import unittest
from PIL import Image
from reel_cinema_writer import complete_story,visual_options,compile_decision
class DecisionsTests(unittest.TestCase):
    def row(self):
        return {'id':'saphir-example','topic':'saphir','seed':{'fait':'Osamu Tezuka crée Princesse Saphir en s’inspirant de la revue Takarazuka.','contexte':'En 1952, un éditeur demande une histoire longue.','detail':'Elle paraît en 1953.','hook':'Le théâtre inspire le manga.'},'records':[{'id':'P1','text':'Takarazuka, Tezuka, 1952, 1953.'}]}
    def story(self):
        return complete_story({'narration':'Comment un spectacle de théâtre a-t-il inspiré Princesse Saphir ? En 1952, un éditeur demande à Osamu Tezuka une histoire longue. Pour cette création, le dessinateur repense à la revue Takarazuka. L’univers du spectacle lui inspire ainsi le manga Princesse Saphir. Le récit commence à paraître en 1953, après cette commande éditoriale.'},self.row())
    def test_exact_failure_short_narration(self):
        with self.assertRaises(ValueError):complete_story({'narration':'Une revue féminine en 1928. Une commande d’un éditeur en 1952. Un manga qui naît du théâtre. Le théâtre, le manga — un seul regard.'},self.row())
    def test_no_hidden_payoff(self):
        s=self.story();self.assertEqual(s['payoff'],s['beats'][-1]['text'])
        self.assertIn('Princesse Saphir',s['narration'])
    def test_slots_prevent_same_first_sentence(self):
        s=self.story();images={'A1':Image.new('RGB',(400,400))};slots,schema=visual_options(s,images,{})
        raw={'language':'relationship','opening_asset':'A1','manipulation':'none'}
        for i,slot in enumerate(slots):
            raw['phrase_'+str(i)]=next(iter(slot))
            if i:raw['action_'+str(i)]='connect'
        p=compile_decision(raw,s,images,{},slots)
        self.assertGreaterEqual(len({e['beat'] for e in p['events']}),3)
        self.assertEqual(sum(e['asset']!='none' for e in p['events']),1)
        raw['phrase_1']=raw['phrase_0']
        with self.assertRaises(ValueError):compile_decision(raw,s,images,{},slots)
