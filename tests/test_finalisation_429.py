"""Qualification P0: aucun transport réel, aucune attente réelle."""
import unittest
from unittest.mock import Mock
from types import SimpleNamespace
from reseau_illyadera import read_request, _request_once_or_read

class TestQuota429(unittest.TestCase):
    def test_read_never_retries_429(self):
        for header in ({}, {'Retry-After': '1'}, {'Retry-After': '0'}):
            with self.subTest(header=header):
                response = SimpleNamespace(status_code=429, headers=header)
                request = Mock(return_value=response)
                pause = Mock()
                self.assertIs(read_request(request, attempts=3, pause=pause), response)
                request.assert_called_once_with()
                pause.assert_not_called()

    def test_transient_then_429_stops(self):
        first = Mock(status_code=503, headers={})
        last = SimpleNamespace(status_code=429, headers={})
        request = Mock(side_effect=[first, last])
        pause = Mock()
        self.assertIs(read_request(request, attempts=3, pause=pause), last)
        self.assertEqual(request.call_count, 2)
        pause.assert_called_once_with(1)
        first.close.assert_called_once_with()

    def test_graphql_query_and_mutation_stop(self):
        for query in ('query Read { viewer { id } }', 'mutation Write { createPost { id } }'):
            with self.subTest(query=query):
                response = SimpleNamespace(status_code=429, headers={'Retry-After': '0'})
                post = Mock(return_value=response)
                self.assertIs(_request_once_or_read(post, 'https://invalid.example', query=query), response)
                post.assert_called_once_with('https://invalid.example')
