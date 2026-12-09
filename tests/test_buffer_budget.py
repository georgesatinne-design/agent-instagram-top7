"""Tests déterministes du budget commun, sans réseau ni secrets réels."""
import datetime as dt
import os
import tempfile
import unittest
from email.utils import format_datetime
from pathlib import Path
from unittest.mock import Mock, patch

import requests

from buffer_budget import BufferCooldown, INITIAL_UNTIL, guarded_post, load, observe, reserve
from reseau_illyadera import graphql_request


class SharedBudgetTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "state.json"
        self.now = INITIAL_UNTIL + 100
        self.headers = {"Authorization": "Bearer fixture"}
        env = patch.dict(os.environ, {"BUFFER_API_KEY": "fixture",
            "ILLYADERA_BUFFER_BUDGET": str(self.path)})
        env.start()
        self.addCleanup(env.stop)

    def test_confirmed_cooldown_without_api_call(self):
        post = Mock()
        with patch("buffer_budget.time.time", return_value=INITIAL_UNTIL - 1):
            with self.assertRaises(BufferCooldown):
                guarded_post(post, "https://api.buffer.com", headers=self.headers)
        post.assert_not_called()

    def test_cooldown_survives_next_process(self):
        reserve(self.path, self.now)
        observe(self.path, Mock(status_code=429, headers={"retry-after": "3600"}), self.now)
        with self.assertRaises(BufferCooldown):
            reserve(self.path, self.now + 3599)
        reserve(self.path, self.now + 3606)

    def test_http_date_retry_after(self):
        when = dt.datetime.fromtimestamp(self.now + 1200, dt.timezone.utc)
        observe(self.path, Mock(status_code=429, headers={"Retry-After": format_datetime(when, usegmt=True)}), self.now)
        self.assertEqual(load(self.path)["blocked_until"], self.now + 1205)

    def test_rate_limit_header(self):
        reserve(self.path, self.now)
        observe(self.path, Mock(status_code=200, headers={"RateLimit": '"100-in-15min";r=2;t=100, "1000-in-30days"; r=0; t=7200'}), self.now)
        with self.assertRaises(BufferCooldown):
            reserve(self.path, self.now + 100)

    def test_rolling_budget(self):
        for i in range(25):
            reserve(self.path, self.now + i)
        with self.assertRaises(BufferCooldown):
            reserve(self.path, self.now + 30)
        reserve(self.path, self.now + 901)

    def test_429_never_retried_and_unknown_delay(self):
        post = Mock(return_value=Mock(status_code=429, headers={}))
        with patch("buffer_budget.time.time", return_value=self.now):
            graphql_request(post, "https://api.buffer.com", query="query Queue { posts }", headers=self.headers)
        post.assert_called_once()
        with self.assertRaises(BufferCooldown):
            reserve(self.path, self.now + 3600)

    def test_short_rate_limit_never_retried(self):
        post = Mock(return_value=Mock(status_code=429, headers={"Retry-After": "1"}))
        with patch("buffer_budget.time.time", return_value=self.now):
            graphql_request(post, "https://api.buffer.com", query="query Queue { posts }", headers=self.headers)
        post.assert_called_once()

    def test_corrupt_state_blocks_live_call(self):
        self.path.write_text("broken")
        post = Mock()
        with self.assertRaises(ValueError):
            guarded_post(post, "https://api.buffer.com", headers=self.headers)
        post.assert_not_called()

    def test_fake_credentials_do_not_consume_real_budget(self):
        post = Mock(return_value=Mock(status_code=200))
        guarded_post(post, "https://api.buffer.com", headers={"Authorization": "Bearer fake-test"})
        post.assert_called_once()
        self.assertFalse(self.path.exists())

    def test_lost_mutation_response_counted_once(self):
        post = Mock(side_effect=requests.Timeout())
        with patch("buffer_budget.time.time", return_value=self.now):
            with self.assertRaises(requests.Timeout):
                graphql_request(post, "https://api.buffer.com", query="mutation Create { createPost }", headers=self.headers)
        post.assert_called_once()
        self.assertEqual(load(self.path)["calls"], [self.now])

    def test_main_with_no_shared_budget_fails_closed(self):
        post = Mock()
        with patch.dict(os.environ, {"GITHUB_ACTIONS":"true","GITHUB_REF":"refs/heads/main","ILLYADERA_BUFFER_BUDGET":""}):
            with self.assertRaises(BufferCooldown):
                guarded_post(post, "https://api.buffer.com", headers=self.headers)
        post.assert_not_called()

    def test_all_live_workflows_share_budget_and_serialization(self):
        root = Path(__file__).resolve().parents[1]
        workflows = [p for p in (root / ".github/workflows").glob("*.yml")
                     if "secrets.BUFFER_API_KEY" in p.read_text() and p.name != "illyadera_orchestration.yml"]
        self.assertEqual(len(workflows), 11)
        for path in workflows:
            with self.subTest(path=path.name):
                s = path.read_text()
                self.assertIn("group: illyadera-buffer-operations", s)
                self.assertIn("queue: max", s)
                self.assertIn("ILLYADERA_BUFFER_BUDGET:", s)
                self.assertIn("actions/cache/restore@v4", s)
                self.assertIn("actions/cache/save@v4", s)
                self.assertIn("if: always() && steps.buffer_budget_restore.outcome == 'success'", s)
