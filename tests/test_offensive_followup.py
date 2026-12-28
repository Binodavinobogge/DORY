"""Recon -> summary -> manual confirmation -> offensive (in a container).

Covers the "button": the manual confirmation authorizes the target in place of
the scope file, the offensive brain's plan, the Docker-backed offensive tool,
and the menu follow-up that never attacks without an explicit yes.
"""
from __future__ import annotations

import os
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import dory.__main__ as cli
from dory.brain.facts import Facts
from dory.evidence import Evidence
from dory.offensive import docker, guard
from dory.offensive.brain import OffensiveBrain, plan, recon_summary
from dory.offensive.catalog import docker_offensive_tools

NMAP_OUT = """PORT    STATE SERVICE
22/tcp  open  ssh
80/tcp  open  http
443/tcp open  ssl/http
"""


def recon():
    return [
        Evidence("web_recon", "https://lab.dory.local", "ok", "",
                 data={"status_code": 200, "final_url": "https://lab.dory.local",
                       "technologies": ["PHP", "Apache"],
                       "headers": {"server": "Apache"}}),
        Evidence("nmap", "https://lab.dory.local", "ok", "",
                 data={"stdout": NMAP_OUT}),
    ]


class CleanEnv(unittest.TestCase):
    def setUp(self):
        self._saved = dict(os.environ)
        guard.clear_session_scope()

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._saved)
        guard.clear_session_scope()


class TestSessionScope(CleanEnv):
    def test_confirmation_authorizes_without_a_scope_file(self):
        os.environ["DORY_OFFENSIVE"] = "1"
        os.environ["DORY_SCOPE_FILE"] = "/nope/does-not-exist.txt"
        self.assertFalse(guard.authorize("lab.dory.local").allowed)   # nothing yet
        guard.authorize_session(["https://lab.dory.local/x"])         # the button
        a = guard.authorize("lab.dory.local")
        self.assertTrue(a.allowed)
        self.assertIn("manual confirmation", a.reason)
        self.assertTrue(guard.authorize("api.lab.dory.local").allowed)  # subdomain
        self.assertFalse(guard.authorize("someone-else.com").allowed)   # not confirmed

    def test_confirmation_still_needs_opt_in(self):
        os.environ.pop("DORY_OFFENSIVE", None)
        guard.authorize_session(["lab.dory.local"])
        self.assertFalse(guard.authorize("lab.dory.local").allowed)   # opt-in off

    def test_clear_revokes(self):
        os.environ["DORY_OFFENSIVE"] = "1"
        os.environ["DORY_SCOPE_FILE"] = "/nope.txt"
        guard.authorize_session(["lab.dory.local"])
        self.assertTrue(guard.authorize("lab.dory.local").allowed)
        guard.clear_session_scope()
        self.assertFalse(guard.authorize("lab.dory.local").allowed)


# what the brain should try against the recon() fixture (web + PHP dynamic,
# ports 22/80/443): every web-injection module, plus the credential ones that
# match an open login port. the rest need a CMS / SMB / API / .git / cloud.
FIXTURE_PLAN = {"nuclei-dast", "nuclei-cve", "sqlmap", "ghauri", "commix",
                "sstimap", "crlfuzz", "dalfox", "wfuzz", "hydra",
                "medusa", "patator"}


class TestPlanAndBrain(CleanEnv):
    def test_plan_from_findings(self):
        tools = docker_offensive_tools(force=True)
        names = {name for name, _ in plan(Facts(recon()), tools)}
        self.assertEqual(names, FIXTURE_PLAN)

    def test_plan_empty_when_nothing_found(self):
        self.assertEqual(plan(Facts([]), docker_offensive_tools(force=True)), [])

    def test_brain_walks_then_stops(self):
        tools = docker_offensive_tools(force=True)
        brain = OffensiveBrain(recon())
        seen, evidence = [], []
        for _ in range(brain.max_steps):
            d = brain.decide("o", tools, evidence)
            if d.action == "stop":
                break
            seen.append(d.tool)
            evidence.append(Evidence(d.tool, "lab", "ok", ""))
        self.assertEqual(seen[0], "nuclei-dast")
        self.assertEqual(set(seen), FIXTURE_PLAN)
        self.assertEqual(brain.decide("o", tools, evidence).action, "stop")

    def test_every_tool_has_a_rule_and_back(self):
        # a module with no rule would never fire; a rule with no module is dead.
        from dory.offensive.brain import OFFENSIVE_RULES
        tools = set(docker_offensive_tools(force=True))
        ruled = {r.tool for r in OFFENSIVE_RULES}
        self.assertEqual(tools, ruled)
        self.assertEqual(len(tools), 17)   # 4 original + 13 added

    def test_targeted_rules_fire_on_the_right_findings(self):
        tools = docker_offensive_tools(force=True)

        def fired(evidence):
            return {name for name, _ in plan(Facts(evidence), tools)}

        # a CMS was recognised -> cmsmap
        cms = [Evidence("web_recon", "https://lab", "ok", "",
                        data={"status_code": 200, "final_url": "https://lab",
                              "technologies": ["WordPress"], "headers": {}})]
        self.assertIn("cmsmap", fired(cms))

        # SMB open -> nxc
        smb = [Evidence("nmap", "lab", "ok", "",
                        data={"stdout": "445/tcp open  microsoft-ds\n"})]
        self.assertIn("nxc", fired(smb))

        # a JSON API -> jwt_tool
        api = [Evidence("web_recon", "https://lab", "ok", "",
                        data={"status_code": 200, "final_url": "https://lab",
                              "headers": {"content-type": "application/json"}})]
        self.assertIn("jwt_tool", fired(api))

        # an exposed .git -> git-dumper
        git = [Evidence("web_recon", "https://lab", "ok", "",
                        data={"status_code": 200, "final_url": "https://lab",
                              "headers": {}}),
               Evidence("http_paths", "https://lab", "ok", "",
                        data={"found_200": ["/.git/config"]})]
        self.assertIn("git-dumper", fired(git))

        # a cloud CNAME on a live site -> subzy
        cloud = [Evidence("web_recon", "https://lab", "ok", "",
                          data={"status_code": 200, "final_url": "https://lab",
                                "headers": {"server": "AmazonS3"}})]
        self.assertIn("subzy", fired(cloud))

    def test_summary_lines(self):
        lines = "\n".join(recon_summary(recon()))
        self.assertIn("PORT", lines)
        self.assertIn("22", lines)
        self.assertIn("nothing", "\n".join(recon_summary([])))


class TestDockerTool(CleanEnv):
    def _tool(self):
        os.environ["DORY_OFFENSIVE"] = "1"
        return docker_offensive_tools(force=True)["sqlmap"]

    def test_blocked_without_confirmation(self):
        os.environ["DORY_OFFENSIVE"] = "1"
        os.environ["DORY_SCOPE_FILE"] = "/nope.txt"
        res = self._tool().run("victim.example", profile="detect")
        self.assertEqual(res.status, "blocked")

    def test_blocked_when_docker_down(self):
        tool = self._tool()
        guard.authorize_session(["lab.dory.local"])
        with mock.patch.object(docker, "engine_ready",
                               return_value=docker.EngineStatus(False, "not running")):
            res = tool.run("lab.dory.local", profile="detect")
        self.assertEqual(res.status, "blocked")
        self.assertIn("not running", res.summary)

    def test_runs_in_container_when_ready(self):
        tool = self._tool()
        guard.authorize_session(["lab.dory.local"])
        done = types.SimpleNamespace(returncode=0, stdout="all parameters appear safe", stderr="")
        with mock.patch.object(docker, "engine_ready",
                               return_value=docker.EngineStatus(True, "ok")), \
                mock.patch.object(docker, "ensure_image", return_value=(True, "image ready")), \
                mock.patch.object(docker, "run_tool", return_value=done) as run:
            res = tool.run("lab.dory.local", profile="detect")
        self.assertEqual(res.status, "ok")
        self.assertEqual(res.data["runner"], "docker")
        self.assertEqual(run.call_args.args[0], "sqlmap")      # binary
        self.assertIn("lab.dory.local", run.call_args.args[1])  # target in args

    def test_build_failure_is_an_error_not_an_attack(self):
        tool = self._tool()
        guard.authorize_session(["lab.dory.local"])
        with mock.patch.object(docker, "engine_ready",
                               return_value=docker.EngineStatus(True, "ok")), \
                mock.patch.object(docker, "ensure_image", return_value=(False, "build failed")), \
                mock.patch.object(docker, "run_tool") as run:
            res = tool.run("lab.dory.local", profile="detect")
        self.assertEqual(res.status, "error")
        run.assert_not_called()


class TestEngineReady(CleanEnv):
    def test_missing_docker(self):
        with mock.patch("dory.offensive.docker.shutil.which", return_value=None):
            st = docker.engine_ready()
        self.assertFalse(st.ready)
        self.assertIn("installed", st.reason)


class TestMenuFollowup(CleanEnv):
    def _menu(self, *answers):
        it = iter(answers)
        out: list[str] = []

        def _input(prompt):
            out.append(prompt)
            return next(it)
        return cli.Menu(input_fn=_input, out=out.append), out

    def test_off_prints_how_to_enable_and_asks_nothing(self):
        os.environ.pop("DORY_OFFENSIVE", None)
        m, out = self._menu()   # no answers: a prompt would raise StopIteration
        store = types.SimpleNamespace(items=recon())
        cli._offensive_followup(m, "lab.dory.local", store)
        text = "\n".join(out)
        self.assertIn("offensive mode is OFF", text)
        self.assertIn("DORY_OFFENSIVE=1", text)

    def test_no_confirmation_attacks_nothing(self):
        os.environ["DORY_OFFENSIVE"] = "1"
        m, out = self._menu("n")
        store = types.SimpleNamespace(items=recon())
        with mock.patch.object(cli, "_launch_offensive") as launch:
            cli._offensive_followup(m, "lab.dory.local", store)
        launch.assert_not_called()
        self.assertTrue(any("staying in recon" in s for s in out))

    def test_yes_launches_the_offensive_run(self):
        os.environ["DORY_OFFENSIVE"] = "1"
        m, out = self._menu("y")
        store = types.SimpleNamespace(items=recon())
        with mock.patch.object(cli, "_launch_offensive") as launch:
            cli._offensive_followup(m, "lab.dory.local", store)
        launch.assert_called_once()

    def test_launch_refuses_without_isolation(self):
        os.environ["DORY_OFFENSIVE"] = "1"
        m, out = self._menu()
        with mock.patch.object(docker, "engine_ready",
                               return_value=docker.EngineStatus(False, "not installed")), \
                mock.patch("dory.sandbox.available_backend", return_value="none"), \
                mock.patch.object(cli, "_run_agent") as run:
            cli._launch_offensive(m, "lab.dory.local", recon())
        run.assert_not_called()
        self.assertTrue(any("isolated environment" in s for s in out))
        self.assertEqual(guard.session_scope(), [])   # nothing left authorized

    def test_launch_uses_docker_and_red_hud(self):
        os.environ["DORY_OFFENSIVE"] = "1"
        m, out = self._menu()
        seen = {}

        def fake_run_agent(menu, brain, tools, objective, target, store, offensive=False):
            seen["offensive"] = offensive
            seen["authorized"] = guard.authorize(target).allowed

        with mock.patch.object(docker, "engine_ready",
                               return_value=docker.EngineStatus(True, "ok")), \
                mock.patch.object(docker, "ensure_image", return_value=(True, "image ready")), \
                mock.patch.object(cli, "_store", return_value=types.SimpleNamespace(
                    run_id="r", items=[])), \
                mock.patch.object(cli, "_run_agent", side_effect=fake_run_agent):
            cli._launch_offensive(m, "lab.dory.local", recon())
        self.assertTrue(seen["offensive"])          # red HUD
        self.assertTrue(seen["authorized"])         # target authorized during the run
        self.assertEqual(guard.session_scope(), [])  # and cleared afterwards


if __name__ == "__main__":
    unittest.main()
