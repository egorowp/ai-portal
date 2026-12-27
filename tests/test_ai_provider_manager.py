"""Unit tests for provider configuration, limits and fallback."""

import json
import os
from dataclasses import replace
import unittest

import httpx
from unittest.mock import patch

from agent.ai_provider_manager import (
    APIConnectionError,
    AIProviderError,
    AIProviderManager,
    GenerationResult,
)


class AIProviderManagerTests(unittest.TestCase):
    def make_manager(self):
        env = {
            "AI_PROVIDER_ORDER": "gemini,groq,openrouter,cloudflare",
            "GEMINI_API_KEY": "test-gemini",
            "GROQ_API_KEY": "test-groq",
            "OPENROUTER_API_KEY": "test-openrouter",
            "CLOUDFLARE_API_TOKEN": "test-cloudflare",
            "CLOUDFLARE_ACCOUNT_ID": "test-account",
            "AI_MAX_GENERATIONS_PER_RUN": "2",
            "AI_MAX_RETRIES": "0",
        }
        with patch.dict(os.environ, env, clear=False):
            return AIProviderManager()

    def test_provider_order_and_cloudflare_url(self):
        manager = self.make_manager()
        self.assertEqual(
            [provider.name for provider in manager.providers],
            ["gemini", "groq", "openrouter", "cloudflare"],
        )
        self.assertIn("test-account", manager.providers[-1].base_url)
        manager.close()

    def test_missing_credentials_disable_provider(self):
        with patch.dict(os.environ, {"AI_PROVIDER_ORDER": "gemini,groq"}, clear=True):
            manager = AIProviderManager()
        self.assertEqual(manager.providers, [])
        manager.close()

    def test_fallback_to_next_provider(self):
        manager = self.make_manager()
        calls = []

        def fake_generate(provider, messages, temperature, max_tokens, validator):
            calls.append(provider.name)
            if provider.name == "gemini":
                raise RuntimeError("simulated provider failure")
            return GenerationResult("{\"ok\": true}", provider.name, provider.model)

        manager._generate_with_provider = fake_generate
        result = manager.generate([{"role": "user", "content": "test"}])
        self.assertEqual(result.provider, "groq")
        self.assertEqual(calls, ["gemini", "groq"])
        self.assertEqual(manager.success_count, 1)
        manager.close()

    def test_success_limit_is_enforced(self):
        manager = self.make_manager()
        manager.success_count = manager.max_generations
        with self.assertRaises(AIProviderError):
            manager.generate([{"role": "user", "content": "test"}])
        manager.close()

    def test_zero_generation_limit_is_respected(self):
        with patch.dict(os.environ, {"AI_MAX_GENERATIONS_PER_RUN": "0"}, clear=False):
            manager = AIProviderManager()
        self.assertEqual(manager.max_generations, 0)
        manager.close()

    def test_zero_provider_request_budget_disables_provider(self):
        env = {
            "AI_PROVIDER_ORDER": "gemini",
            "GEMINI_API_KEY": "test-gemini",
            "AI_GEMINI_MAX_REQUESTS": "0",
        }
        with patch.dict(os.environ, env, clear=False):
            manager = AIProviderManager()
        self.assertEqual(manager.providers[0].max_requests, 0)
        self.assertFalse(manager._can_use(manager.providers[0]))
        manager.close()


    def test_circuit_breaker_disables_provider_for_current_run(self):
        with patch.dict(os.environ, {"AI_CIRCUIT_BREAKER_THRESHOLD": "2"}, clear=False):
            manager = self.make_manager()
        provider = manager.providers[0]
        manager.transient_failures[provider.name] = 2
        manager.disabled_providers.add(provider.name)
        self.assertFalse(manager._can_use(provider))
        self.assertTrue(manager._can_use(manager.providers[1]))
        manager.close()


    def test_circuit_breaker_opens_after_consecutive_transient_failures(self):
        with patch.dict(os.environ, {"AI_CIRCUIT_BREAKER_THRESHOLD": "2"}, clear=False):
            manager = self.make_manager()
        manager.max_retries = 2
        provider = manager.providers[0]

        class FakeCompletions:
            def create(self, **kwargs):
                raise APIConnectionError(
                    message="temporary network failure",
                    request=httpx.Request("POST", "https://example.test"),
                )

        class FakeClient:
            chat = type("Chat", (), {"completions": FakeCompletions()})()

        manager._get_client = lambda _provider: FakeClient()
        with patch("agent.ai_provider_manager.time.sleep", return_value=None):
            with self.assertRaises(APIConnectionError):
                manager._generate_with_provider(
                    provider, [{"role": "user", "content": "test"}], 0.2, 100, None
                )

        self.assertEqual(manager.transient_failures[provider.name], 2)
        self.assertIn(provider.name, manager.disabled_providers)
        self.assertFalse(manager._can_use(provider))
        self.assertEqual(manager.request_counts[provider.name], 2)
        manager.close()

    def test_second_pass_does_not_use_up_the_article_limit(self):
        manager = self.make_manager()
        manager.success_count = manager.max_generations
        manager._generate_with_provider = lambda provider, *_: GenerationResult("{}", provider.name, provider.model)
        manager.generate([{"role": "user", "content": "test"}], counts_toward_limit=False)
        self.assertEqual(manager.success_count, manager.max_generations)
        manager.close()

    def test_invalid_answer_is_asked_for_once_more(self):
        manager = self.make_manager()
        manager.max_retries = 1
        answers = ["not json", "{}"]
        requests = []

        class FakeCompletions:
            def create(self, **kwargs):
                requests.append(kwargs)
                message = type("Message", (), {"content": answers.pop(0)})()
                return type("Response", (), {"choices": [type("Choice", (), {"message": message})()]})()

        manager._get_client = lambda _provider: type(
            "Client", (), {"chat": type("Chat", (), {"completions": FakeCompletions()})()})()
        with patch("agent.ai_provider_manager.time.sleep", return_value=None):
            result = manager._generate_with_provider(
                manager.providers[0], [{"role": "user", "content": "test"}], 0.2, 100, json.loads)
        self.assertEqual(result.text, "{}")
        self.assertEqual(requests[0]["response_format"], {"type": "json_object"})
        manager.close()

    def test_requests_wait_for_the_tokens_per_minute_limit(self):
        manager = self.make_manager()
        provider = replace(manager.providers[0], tokens_per_minute=8000)
        with patch("agent.ai_provider_manager.time") as clock:
            clock.monotonic.return_value = 100.0
            first = manager._wait_for_tokens(provider, 6000)
            clock.sleep.assert_not_called()
            first[1] = 5000.0  # the real usage was lower
            clock.monotonic.return_value = 110.0
            manager._wait_for_tokens(provider, 3000)
            clock.sleep.assert_not_called()
            manager._wait_for_tokens(provider, 3000)
            clock.sleep.assert_called_once_with(51.0)
        manager.close()

    def test_request_budget_counts_each_attempt(self):
        manager = self.make_manager()
        provider = manager.providers[0]
        provider = type(provider)(provider.name, provider.api_key, provider.base_url, provider.model, 1)
        self.assertTrue(manager._reserve_request(provider))
        self.assertFalse(manager._reserve_request(provider))
        self.assertEqual(manager.request_counts[provider.name], 1)
        manager.close()


if __name__ == "__main__":
    unittest.main()
