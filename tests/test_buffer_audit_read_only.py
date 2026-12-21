import os
import unittest
from unittest.mock import patch
from anecdotes_auto.buffer import ORG_QUERY,SCHEDULED_QUEUE_QUERY,CREATE
from reseau_illyadera import audit_read_allowed

class AuditReadOnlyTests(unittest.TestCase):
    def test_strict_scope(self):
        env={'ILLYADERA_BUFFER_READ_ONLY':'1','GITHUB_ACTIONS':'true',
             'GITHUB_REF':'refs/heads/main','GITHUB_REPOSITORY':'georgesatinne-design/agent-instagram-top7',
             'BUFFER_API_KEY':'fake'}
        headers={'Authorization':'Bearer fake'}
        def allowed(q,url='https://api.buffer.com',payload=None):
            return audit_read_allowed(url,q,{'query':q,'variables':{}} if payload is None else payload,headers)
        with patch.dict(os.environ,env,clear=True),patch('reseau_illyadera.prive.active',return_value=False):
            self.assertTrue(allowed(ORG_QUERY))
            self.assertTrue(allowed(SCHEDULED_QUEUE_QUERY))
            self.assertFalse(allowed(CREATE))
            self.assertFalse(allowed(ORG_QUERY+' mutation X {x}'))
            self.assertFalse(allowed(ORG_QUERY,'https://example.com'))
            self.assertFalse(allowed(ORG_QUERY,payload={'query':CREATE,'variables':{}}))
            with patch.dict(os.environ,{'GITHUB_REF':'refs/heads/test'}):
                self.assertFalse(allowed(ORG_QUERY))
            with patch.dict(os.environ,{'GITHUB_REPOSITORY':'georgesatinne-design/illyadera-atelier-prive'}):
                self.assertFalse(allowed(ORG_QUERY))
            with patch('reseau_illyadera.prive.active',return_value=True):
                self.assertFalse(allowed(ORG_QUERY))
