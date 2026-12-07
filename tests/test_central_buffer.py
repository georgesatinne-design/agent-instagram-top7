import datetime as dt,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch,Mock
from central_buffer import request,summary,QUEUE,ORG,CentralBufferError,response
from calendrier_editorial import next_weekly
from central_schedule import decisions
class CentralTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'session.json'
        self.env=patch.dict('os.environ',{'ILLYADERA_CENTRAL_SESSION':str(self.path),'ILLYADERA_BUFFER_BUDGET':'','BUFFER_API_KEY':'fake','BUFFER_CHANNEL_ID':'channel','BUFFER_ORGANIZATION_ID':'org'})
        self.env.start();self.addCleanup(self.env.stop)
        self.rows=[]
        self.remote=Mock(side_effect=self.transport)
        self.fail=False
        self.due=next_weekly('BD')
    def transport(self,url,**kw):
        q=kw['json']['query'];v=kw['json'].get('variables') or {}
        if 'query ScheduledQueue' in q:
            return response({'data':{'posts':{'pageInfo':{'hasNextPage':False},'edges':[{'node':p} for p in self.rows]}}})
        if 'mutation Create' in q:
            if self.fail:raise TimeoutError('Lost response')
            p=v['input'];node={'id':'p'+str(len(self.rows)),'channelId':'channel','text':p['text'],'dueAt':p['dueAt'],'status':'scheduled','metadata':{'type':'post'}}
            self.rows.append(node)
            return response({'data':{'createPost':{'post':{k:node[k] for k in ('id','dueAt','status')}}}})
        raise AssertionError(q)
    def call(self,q,v):
        return request(self.remote,'https://api.buffer.com',headers={'Authorization':'Bearer fake'},json={'query':q,'variables':v})
    def queue(self):return self.call(QUEUE,{'organizationId':'org','channelId':'channel','cursor':None})
    def mutation(self):
        return self.call('mutation Create($input: CreatePostInput!) {createPost(input:$input){post{id dueAt status}}}',{'input':{'text':'📚 TOP 7 BD','channelId':'channel','dueAt':self.due,'schedulingType':'automatic','metadata':{'instagram':{'type':'post'}}}})
    def test_same_queue_reads_coalesced_and_write_fresh(self):
        for _ in range(10):self.queue()
        self.assertEqual(self.remote.call_count,1)
        self.mutation()
        self.assertEqual(self.remote.call_count,3)
        self.queue()
        self.assertEqual(len(self.rows),1)
        self.assertEqual(summary(self.path)['saved_reads'],9)
        self.assertEqual(self.remote.call_count,4)
        with self.assertRaises(CentralBufferError):self.mutation()
        self.assertEqual(len(self.rows),1)
    def test_external_change_blocks_before_write(self):
        self.queue();self.rows.append({'id':'external','channelId':'channel','status':'scheduled','text':'Other','dueAt':self.due,'metadata':{'type':'post'}})
        with self.assertRaises(CentralBufferError):self.mutation()
        self.assertEqual(summary(self.path)['mutations'],0)
    def test_lost_response_stops_further_mutations(self):
        self.queue();self.fail=True
        with self.assertRaises(TimeoutError):self.mutation()
        count=self.remote.call_count
        with self.assertRaises(CentralBufferError):self.mutation()
        self.assertEqual(self.remote.call_count,count)
        self.assertTrue(summary(self.path)['halt'])
    def test_full_queue_never_mutates(self):
        self.rows=[{'id':str(i),'channelId':'channel','status':'scheduled','text':'Other','dueAt':self.due,'metadata':{'type':'post'}} for i in range(10)]
        self.queue()
        with self.assertRaises(CentralBufferError):self.mutation()
        self.assertEqual(summary(self.path)['mutations'],0)
    def test_known_outage_still_prepares_content(self):
        now=dt.datetime(2026,12,9,8,tzinfo=dt.timezone.utc)
        d=decisions(Path(self.temp.name),now,'full',False)
        self.assertTrue(d['bd'])
        self.assertFalse(d['anecdotes']);self.assertFalse(d['story']);self.assertFalse(d['audit'])
    def test_late_cycle_only_story(self):
        now=dt.datetime(2026,12,9,18,16,tzinfo=dt.timezone.utc)
        d=decisions(Path(self.temp.name),now,'story',True)
        self.assertEqual({k for k,v in d.items() if v},{'story','api_ready'})
