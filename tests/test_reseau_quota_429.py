"""Regression tests: a quota refusal must never trigger another request."""
from unittest.mock import Mock
import unittest

from reseau_illyadera import read_request, _request_once_or_read


class QuotaRetryTests(unittest.TestCase):
    def test_429_never_retried(self):
        for headers in ({}, {"Retry-After": "1"}, {"Retry-After": "0"}):
            with self.subTest(headers=headers):
                response = Mock(status_code=429, headers=headers)
                request = Mock(return_value=response)
                pause = Mock()
                self.assertIs(read_request(request, attempts=3, pause=pause), response)
                request.assert_called_once()
                pause.assert_not_called()

    def test_transient_server_error_can_retry(self):
        first = Mock(status_code=503, headers={})
        second = Mock(status_code=200)
        request = Mock(side_effect=[first, second])
        pause = Mock()
        self.assertIs(read_request(request, attempts=2, pause=pause), second)
        self.assertEqual(request.call_count, 2)
        first.close.assert_called_once()
        pause.assert_called_once_with(1)

    def test_mutation_never_retried(self):
        response = Mock(status_code=503)
        post = Mock(return_value=response)
        self.assertIs(_request_once_or_read(post, "https://example.invalid",
                      query="mutation Publish { publish }"), response)
        post.assert_called_once()
