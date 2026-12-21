"""Test del modulo LLM e del validatore. Nessuna rete: l'HTTP e' simulato.

    python -m unittest discover -s tests -v
"""
import io
import json
import os
import unittest
from unittest import mock

from dory.brain.llm_brain import LLMBrain
from dory.brain.validate import InvalidDecision, extract_json, parse_decision
from dory.llm import LLMError, load_config, make_client
from dory.llm.providers import LLMClient
from dory.tools.base import Tool, ToolResult
from dory.tools.command_tool import CommandTool


class DummyTool(Tool):
    name = "web_recon"
    description = "test"

    def param_help(self):
        return {"timeout": "secondi"}

    def run(self, target, **params):
        return ToolResult(status="ok", summary="ok")


TOOLS = {
    "web_recon": DummyTool(),
    "nmap": CommandTool("nmap", "nmap", ["{target}"], "porte",
                        profiles={"fast": ["-F", "{target}"], "service": ["-sV", "{target}"]}),
}

CLEAN_ENV = {k: v for k, v in os.environ.items() if not k.startswith("DORY_LLM")
             and not k.endswith("_API_KEY")}


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def fake_urlopen(reply_body, seen):
    def _open(req, timeout=None, context=None):
        seen.append(req)
        return FakeResponse(json.dumps(reply_body).encode())
    return _open


class ScriptedClient(LLMClient):
    """Client finto che risponde con frasi preparate in anticipo."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []
        self.base_url, self.model = "fake://", "fake"

    def chat(self, system, user):
        self.calls.append(user)
        return self.replies.pop(0)


class TestValidator(unittest.TestCase):
    def test_valid_tool_decision(self):
        d = parse_decision('{"action":"use_tool","tool":"nmap","params":{"profile":"fast"}}', TOOLS)
        self.assertEqual((d.tool, d.params), ("nmap", {"profile": "fast"}))

    def test_json_inside_markdown_and_think(self):
        text = "<think>{\"action\":\"x\"}</think> ecco:\n```json\n{\"action\": \"stop\", \"conclusion\": \"fine\"}\n```"
        self.assertEqual(parse_decision(text, TOOLS).conclusion, "fine")

    def test_rejects(self):
        bad = [
            "nessun json qui",
            '{"action":"rm -rf"}',
            '{"action":"use_tool","tool":"metasploit"}',
            '{"action":"use_tool","tool":"nmap","params":{"profile":"aggressive"}}',
            '{"action":"use_tool","tool":"nmap","params":{"args":"-p- ; rm"}}',
            '{"action":"use_tool","tool":"web_recon","params":{"timeout":{"a":1}}}',
            '{"action":"use_tool","tool":"web_recon","params":"timeout=3"}',
        ]
        for text in bad:
            with self.subTest(text=text), self.assertRaises(InvalidDecision):
                parse_decision(text, TOOLS)

    def test_extract_first_object(self):
        self.assertEqual(extract_json('a {"x": 1} b {"y": 2}'), {"x": 1})


class TestLLMBrain(unittest.TestCase):
    def test_retries_then_succeeds(self):
        client = ScriptedClient(["boh", '{"action":"use_tool","tool":"web_recon","params":{}}'])
        d = LLMBrain(client=client).decide("obj", TOOLS, [])
        self.assertEqual(d.tool, "web_recon")
        self.assertIn("NON VALIDA", client.calls[1])

    def test_gives_up_safely(self):
        client = ScriptedClient(['{"action":"use_tool","tool":"hydra"}'] * 3)
        d = LLMBrain(client=client, max_retries=2).decide("obj", TOOLS, [])
        self.assertEqual(d.action, "stop")
        self.assertEqual(len(client.calls), 3)


@mock.patch.dict(os.environ, CLEAN_ENV, clear=True)
class TestProviders(unittest.TestCase):
    def test_default_is_lmstudio(self):
        c = make_client()
        self.assertEqual((c.provider.name, c.base_url), ("lmstudio", "http://localhost:1234/v1"))

    def test_old_env_vars_still_work(self):
        os.environ["DORY_LLM_URL"] = "http://box:9999/v1"
        os.environ["DORY_LLM_MODEL"] = "m"
        c = make_client()
        self.assertEqual((c.provider.name, c.base_url, c.model), ("custom", "http://box:9999/v1", "m"))

    def test_missing_key_and_model(self):
        with self.assertRaises(LLMError):
            make_client(provider="anthropic")          # niente ANTHROPIC_API_KEY
        with self.assertRaises(LLMError):
            make_client(provider="ollama")             # niente modello
        with self.assertRaises(LLMError):
            make_client(provider="nonesiste")

    def test_openai_compatible_request(self):
        seen = []
        body = {"choices": [{"message": {"content": "OK"}}]}
        with mock.patch("urllib.request.urlopen", fake_urlopen(body, seen)):
            c = make_client(provider="groq", model="m", api_key="k")
            self.assertEqual(c.chat("sys", "ciao"), "OK")
        req = seen[0]
        self.assertEqual(req.full_url, "https://api.groq.com/openai/v1/chat/completions")
        self.assertEqual(req.get_header("Authorization"), "Bearer k")
        sent = json.loads(req.data)
        self.assertEqual(sent["messages"][0], {"role": "system", "content": "sys"})

    def test_anthropic_request(self):
        seen = []
        body = {"content": [{"type": "text", "text": "OK"}]}
        os.environ["ANTHROPIC_API_KEY"] = "sk-test"
        with mock.patch("urllib.request.urlopen", fake_urlopen(body, seen)):
            c = make_client(provider="anthropic")
            self.assertEqual(c.chat("sys", "ciao"), "OK")
        req = seen[0]
        self.assertEqual(req.full_url, "https://api.anthropic.com/v1/messages")
        self.assertEqual(req.get_header("X-api-key"), "sk-test")
        sent = json.loads(req.data)
        self.assertEqual(sent["system"], "sys")
        self.assertEqual(sent["messages"], [{"role": "user", "content": "ciao"}])

    def test_config_priority(self):
        os.environ["DORY_LLM_PROVIDER"] = "ollama"
        os.environ["DORY_LLM_MODEL"] = "da-env"
        cfg = load_config(model="da-argomento")
        self.assertEqual((cfg.provider, cfg.model), ("ollama", "da-argomento"))


if __name__ == "__main__":
    unittest.main()
