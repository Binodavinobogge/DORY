"""Test delle funzionalita' della roadmap: database, report da DB, sandbox,
moduli offensivi (guardiano), multi-agente, dashboard web.

Girano senza rete e senza strumenti esterni installati: usano un bersaglio
finto e un cervello finto. Lancia con:  python -m unittest -v
"""
from __future__ import annotations

import http.client
import os
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dory import db, report
from dory.agent import Agent
from dory.brain.base import Brain, Decision
from dory.multi import AgentJob, MultiAgent
from dory.offensive import authorize, offensive_tools
from dory.offensive.catalog import offensive_tools as force_offensive
from dory.sandbox import SandboxConfig, available_backend, run_sandboxed
from dory.tools.base import Tool, ToolResult


# ---- un cervello e uno strumento finti (niente rete) ----

class EchoTool(Tool):
    name = "echo"
    description = "strumento finto per i test"

    def run(self, target: str, **params) -> ToolResult:
        return ToolResult(status="ok", summary=f"echo {target}",
                          data={"stdout": f"ciao {target}"})


class OneShotBrain(Brain):
    """Usa 'echo' una volta, poi si ferma con una conclusione."""

    def decide(self, objective, tools, evidence) -> Decision:
        if not evidence:
            return Decision(action="use_tool", tool="echo", reason="provo echo")
        return Decision(action="stop", reason="fatto", conclusion="tutto ok")


def make_tools() -> dict:
    return {"echo": EchoTool()}


class TestDatabase(unittest.TestCase):
    def test_store_and_read(self):
        with tempfile.TemporaryDirectory() as d:
            dbp = os.path.join(d, "t.db")
            store = db.SqliteEvidenceStore(dbp, objective="obj", target="host")
            agent = Agent(OneShotBrain(), make_tools(), store, log=lambda *_: None)
            agent.run("obj", "host")

            runs = db.list_runs(dbp)
            self.assertEqual(len(runs), 1)
            self.assertEqual(runs[0]["target"], "host")
            self.assertEqual(runs[0]["n_evidence"], 1)
            self.assertEqual(runs[0]["conclusion"], "tutto ok")

            items = db.load_evidence(dbp, store.run_id)
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0]["tool"], "echo")
            self.assertIsInstance(items[0]["data"], dict)  # deserializzato

    def test_import_jsonl(self):
        with tempfile.TemporaryDirectory() as d:
            run_dir = os.path.join(d, "ev", "20200101-000000")
            os.makedirs(run_dir)
            with open(os.path.join(run_dir, "evidence.jsonl"), "w") as f:
                f.write('{"id":"a1","tool":"nmap","target":"h","status":"ok",'
                        '"summary":"s","params":{},"data":{},"timestamp":"t"}\n')
            dbp = os.path.join(d, "t.db")
            rid = db.import_jsonl(dbp, run_dir)
            self.assertEqual(rid, "20200101-000000")
            self.assertEqual(len(db.load_evidence(dbp, rid)), 1)


class TestReportFromDb(unittest.TestCase):
    def test_markdown(self):
        with tempfile.TemporaryDirectory() as d:
            dbp = os.path.join(d, "t.db")
            store = db.SqliteEvidenceStore(dbp, objective="obj", target="host")
            Agent(OneShotBrain(), make_tools(), store, log=lambda *_: None).run("obj", "host")
            md = report.build_markdown_from_db(dbp, store.run_id)
            self.assertIn("# Report DORY", md)
            self.assertIn("echo", md)
            out = report.generate_from_db(dbp, store.run_id,
                                          out_path=os.path.join(d, "r.md"))
            self.assertTrue(os.path.exists(out))


class TestSandbox(unittest.TestCase):
    def test_backend_detected(self):
        self.assertIn(available_backend(),
                      {"bubblewrap", "firejail", "rlimit", "none"})

    def test_run_echo(self):
        # 'echo' esiste su qualsiasi Unix; verifica che la sandbox esegua davvero
        res = run_sandboxed(["echo", "sandbox-ok"], SandboxConfig(), timeout=20)
        self.assertEqual(res.returncode, 0)
        self.assertIn("sandbox-ok", res.stdout)
        self.assertIn(res.backend, {"bubblewrap", "firejail", "rlimit", "none"})


class TestOffensiveGuard(unittest.TestCase):
    def setUp(self):
        self._saved = dict(os.environ)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._saved)

    def test_blocked_when_disabled(self):
        os.environ.pop("DORY_OFFENSIVE", None)
        self.assertEqual(offensive_tools(), {})            # non compaiono
        self.assertFalse(authorize("localhost").allowed)   # e non autorizza

    def test_blocked_without_scope(self):
        os.environ["DORY_OFFENSIVE"] = "1"
        os.environ["DORY_SCOPE_FILE"] = "/nope/non-esiste.txt"
        a = authorize("localhost")
        self.assertFalse(a.allowed)
        self.assertIn("scope", a.reason.lower())

    def test_allowed_in_scope(self):
        with tempfile.TemporaryDirectory() as d:
            scope = os.path.join(d, "scope.txt")
            with open(scope, "w") as f:
                f.write("# test\nlocalhost\n10.0.0.0/24\nesempio.it\n")
            os.environ["DORY_OFFENSIVE"] = "1"
            os.environ["DORY_SCOPE_FILE"] = scope
            self.assertTrue(authorize("localhost").allowed)
            self.assertTrue(authorize("10.0.0.5").allowed)          # dentro CIDR
            self.assertTrue(authorize("api.esempio.it").allowed)    # sottodominio
            self.assertTrue(authorize("http://esempio.it/x").allowed)  # url
            self.assertFalse(authorize("altro.com").allowed)        # fuori scope

    def test_tool_refuses_execution(self):
        # con opt-in ma senza scope, lo strumento NON deve eseguire
        os.environ["DORY_OFFENSIVE"] = "1"
        os.environ["DORY_SCOPE_FILE"] = "/nope.txt"
        tool = force_offensive(force=True)["sqlmap"]
        res = tool.run("vittima-a-caso.com", profile="detect")
        self.assertEqual(res.status, "blocked")


class TestMultiAgent(unittest.TestCase):
    def test_parallel_runs(self):
        with tempfile.TemporaryDirectory() as d:
            dbp = os.path.join(d, "t.db")

            def store_factory(job: AgentJob):
                return db.SqliteEvidenceStore(dbp, objective=job.objective,
                                              target=job.target)

            jobs = [AgentJob(target=f"host{i}") for i in range(5)]
            multi = MultiAgent(OneShotBrain, make_tools(), store_factory,
                               max_steps=5, max_workers=3)
            results = multi.run(jobs)
            self.assertEqual(len(results), 5)
            self.assertTrue(all(r.error is None for r in results))
            self.assertEqual(len(db.list_runs(dbp)), 5)   # 5 run distinte


class TestWebDashboard(unittest.TestCase):
    def test_pages(self):
        from dory.web.server import make_handler
        from http.server import ThreadingHTTPServer

        with tempfile.TemporaryDirectory() as d:
            dbp = os.path.join(d, "t.db")
            store = db.SqliteEvidenceStore(dbp, objective="obj", target="host")
            Agent(OneShotBrain(), make_tools(), store, log=lambda *_: None).run("obj", "host")
            rid = store.run_id

            httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(dbp))
            port = httpd.server_address[1]
            t = threading.Thread(target=httpd.handle_request)  # una richiesta per volta
            try:
                for path, needle in [("/", "Run"), (f"/run/{rid}", "Prove"),
                                     (f"/report/{rid}", "Report DORY"),
                                     ("/api/runs", "run_id")]:
                    th = threading.Thread(target=httpd.handle_request)
                    th.start()
                    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                    conn.request("GET", path)
                    resp = conn.getresponse()
                    body = resp.read().decode("utf-8")
                    self.assertEqual(resp.status, 200, path)
                    self.assertIn(needle, body, path)
                    conn.close()
                    th.join(timeout=5)
            finally:
                httpd.server_close()


if __name__ == "__main__":
    unittest.main()
