import unittest
from buffer_confirmation import confirmed_post
from buffer_client import _mutation_result
from anecdotes_auto.buffer import Buffer,BufferError
from unittest.mock import Mock

DUE='2026-12-11T16:00:00Z'
def reply(**fields):
    return {'__typename':'PostActionSuccess','post':{'id':'p','status':'scheduled','dueAt':DUE,**fields}}

class CommonConfirmationTests(unittest.TestCase):
    def test_timezone_equivalent_dates(self):
        self.assertEqual(confirmed_post(reply(dueAt='2026-12-11T17:00:00+01:00'),DUE)['id'],'p')
    def test_missing_or_unproven_date_never_confirmed(self):
        for value in (None,'','2026-12-11T16:00:00','2026-12-11T16:01:00Z'):
            with self.subTest(value=value),self.assertRaises(RuntimeError):
                confirmed_post(reply(dueAt=value),DUE)
    def test_wrong_id_and_status_rejected(self):
        with self.assertRaises(RuntimeError):confirmed_post(reply(),DUE,expected_id='other')
        for status in ('draft','buffer','sent',None):
            with self.assertRaises(RuntimeError):confirmed_post(reply(status=status),DUE)
    def test_non_success_type_and_explicit_error_rejected(self):
        for row in (None,[],{'message':'fixture-secret'},dict(reply(),__typename='MutationError')):
            with self.assertRaises(RuntimeError) as ctx:confirmed_post(row,DUE)
            self.assertNotIn('fixture-secret',str(ctx.exception))
    def test_top_and_anecdote_share_strict_contract(self):
        with self.assertRaises(RuntimeError):_mutation_result('fixture',{'createPost':reply(dueAt=None)},'createPost',DUE)
        buffer=Buffer(api_key='fixture',channel_id='chan',organization_id='org')
        buffer.call=Mock(return_value={'createPost':reply(dueAt=None)})
        with self.assertRaises(BufferError):buffer.create('📚 ANECDOTE BD',DUE,[])
        buffer.call.assert_called_once()
