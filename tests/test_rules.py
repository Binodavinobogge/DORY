"""The rule-based brain: one "if" per tool, no dead ends, no hangs."""
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

from dory.agent import Agent
from dory.brain.facts import Facts
from dory.brain.rule_brain import RULES, RuleBrain
from dory.evidence import Evidence, EvidenceStore
from dory.tools.base import Tool, ToolResult
from dory.tools.catalog import default_tools
from dory.tools.command_tool import CommandTool
from dory.tools.target import parse_target

PY = sys.executable


def ev(tool, target="lab", status="ok", **data):
    return Evidence(tool, target, status, "s", data=data)


def recon(target="lab", final="http://lab", techs=(), **data):
    return ev("web_recon", target, asked_url=final, final_url=final,
              technologies=list(techs), **data)


def nmap(*ports, target="lab"):
    return ev("nmap", target, stdout="\n".join(f"{p}/tcp open  svc" for p in ports))


class Fake(Tool):
    """Stands in for a catalog tool: same params, answers from a script."""

    def __init__(self, real, answer=None, absent=False):
        self.name, self.real, self.absent = real.name, real, absent
        self.answer = answer or ToolResult("ok", "s", {"stdout": ""})
        self.calls = []

    def param_choices(self):
        return self.real.param_choices()

    def missing(self):
        return "not installed" if self.absent else None

    def run(self, target, **params):
        self.calls.append(params)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def fakes(answers=None, absent=()):
    return {n: Fake(t, (answers or {}).get(n), n in absent)
            for n, t in default_tools().items()}


def run(tools, target="lab"):
    with tempfile.TemporaryDirectory() as d:
        store = EvidenceStore(d)
        log = []
        Agent(RuleBrain(), tools, store, log=log.append).run("o", target)
    return [e.tool for e in store.items], "\n".join(log)


def wanted(*evidence):
    """Every rule whose "if" is true for this evidence."""
    f = Facts(evidence)
    return {r.tool for r in RULES if r.when(f)}


class TestTable(unittest.TestCase):
    def test_every_tool_has_exactly_one_rule(self):
        names = [r.tool for r in RULES]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(set(names), set(default_tools()))
        self.assertEqual(len(names), 62)

    def test_every_rule_can_fire(self):
        env = {"SHODAN_API_KEY": "x", "PDCP_API_KEY": "x"}
        base = dict(target="www.example.com", final="https://www.example.com")
        with mock.patch.dict(os.environ, env):
            fired = set()
            for cms in ("WordPress", "Joomla", "Drupal"):
                fired |= wanted(
                    recon(techs=[cms, "PHP"], scripts=1,
                          headers={"access-control-allow-origin": "*",
                                   "server": "AmazonS3", "x-amz-id-2": "1"}, **base),
                    nmap(80, 111, 139, 161, 389, 443, 445, target="www.example.com"),
                    ev("dig", stdout="example.com. 60 IN MX 10 mx.example.com."),
                    ev("sslscan", stdout="TLSv1.0   \x1b[33menabled\x1b[0m"))
            fired |= wanted(recon(**base))
        self.assertEqual({r.tool for r in RULES} - fired, set())


class TestConditions(unittest.TestCase):
    def test_starts_from_web_recon(self):
        first = RuleBrain().decide("o", fakes(), [])
        self.assertEqual((first.action, first.tool), ("use_tool", "web_recon"))

    def test_no_website_no_web_tools(self):
        self.assertEqual(wanted(ev("web_recon", "example.com", "error")) & {"whatweb", "nuclei", "sslscan"},
                         set())

    def test_cms_picks_its_own_scanner(self):
        for tech, tool in (("WordPress", "wpscan"), ("Generator: Joomla! 5", "joomscan"),
                           ("Drupal", "droopescan")):
            got = wanted(recon(techs=[tech])) & {"wpscan", "joomscan", "droopescan", "cmseek"}
            self.assertEqual(got, {tool})
        self.assertIn("cmseek", wanted(recon()))

    def test_site_that_says_200_to_everything_is_not_wordpress(self):
        paths = {"/wp-login.php": 200, "/.env": 200}
        self.assertNotIn("wpscan", wanted(recon(), ev("http_paths", results=paths,
                                                      found_200=list(paths))))
        paths = {"/wp-login.php": 200, "/.env": 404}
        self.assertIn("wpscan", wanted(recon(), ev("http_paths", results=paths,
                                                   found_200=["/wp-login.php"])))

    def test_services_follow_the_open_ports(self):
        services = {"enum4linux", "smbmap", "smbclient", "nbtscan", "showmount", "ldapsearch"}
        self.assertEqual(wanted(nmap(22)) & services, set())
        self.assertEqual(wanted(nmap(2049)) & services, {"showmount"})
        self.assertEqual(wanted(nmap(389)) & services, {"ldapsearch"})
        self.assertEqual(wanted(nmap(445)) & services,
                         {"enum4linux", "smbmap", "smbclient", "nbtscan"})

    def test_ports_from_every_scanner(self):
        for tool, text in (("masscan", "Discovered open port 445/tcp on 10.0.0.5"),
                           ("rustscan", "Open 10.0.0.5:445"), ("naabu", "10.0.0.5:445")):
            self.assertEqual(Facts([ev(tool, stdout=text)]).ports, {445}, tool)
        self.assertEqual(Facts([ev("nmap", stdout="445/tcp filtered smb")]).ports, set())

    def test_domain_tools_only_for_public_domains(self):
        domain_only = {"dig", "subfinder", "dnsrecon", "gau"}
        for t in ("10.0.0.5", "nas.local", "localhost", "8.8.8.8"):
            self.assertEqual(wanted(recon(t, "http://" + t)) & domain_only, set(), t)
        self.assertEqual(wanted(recon("example.com", "http://example.com")) & domain_only,
                         domain_only)

    def test_nikto_stays_out_when_a_firewall_is_there(self):
        self.assertIn("nikto", wanted(recon()))
        self.assertNotIn("nikto", wanted(recon(), ev("wafw00f", stdout="is behind Cloudflare")))

    def test_tls_depends_on_what_answered(self):
        self.assertNotIn("sslscan", wanted(recon()))
        self.assertIn("sslscan", wanted(recon(final="https://lab")))
        self.assertIn("sslscan", wanted(recon(), nmap(443)))
        # http://lab:8080 : port 443 is another service, not this site
        self.assertNotIn("sslscan", wanted(recon("http://lab:8080", "http://lab:8080"),
                                           nmap(443)))

    def test_redirect_to_another_site_does_not_count(self):
        f = Facts([ev("web_recon", "http://lab", asked_url="http://lab",
                      final_url="https://elsewhere.com/")])
        self.assertEqual((f.scheme, f.https), ("http", False))

    def test_snmp_chain(self):
        quiet = ev("onesixtyone", stdout="Scanning 1 hosts, 2 communities")
        loud = ev("onesixtyone", stdout="Scanning 1 hosts, 2 communities\n"
                                        "10.0.0.5 [public] Linux lab")
        self.assertNotIn("snmpwalk", wanted(quiet))
        self.assertIn("snmpwalk", wanted(loud))


class TestRun(unittest.TestCase):
    def test_next_in_line_takes_over(self):
        err = ToolResult("error", "s")
        used, _ = run(fakes({"nmap": err}, absent=("naabu",)))
        self.assertIn("rustscan", used)
        self.assertNotIn("naabu", used)
        self.assertNotIn("masscan", used)   # rustscan worked: enough

    def test_everything_fails_and_the_run_still_ends(self):
        for answer in (ToolResult("error", "s"), RuntimeError("boom")):
            tools = fakes({n: answer for n in default_tools()})
            used, log = run(tools, "example.com")
            self.assertEqual(len(used), len(set(used)))
            self.assertIn("STOP", log)

    def test_long_run_is_not_cut_at_12_steps(self):
        site = ToolResult("ok", "s", {"final_url": "https://example.com",
                                      "asked_url": "https://example.com"})
        used, log = run(fakes({"web_recon": site}), "example.com")
        self.assertGreater(len(used), 12)
        self.assertIn("STOP", log)

    def test_missing_tools_are_named(self):
        used, log = run(fakes(absent=("nmap", "naabu", "rustscan", "masscan")))
        self.assertNotIn("nmap", used)
        self.assertIn("not installed: nmap", log)

    def test_plain_http_site_gets_http_urls(self):
        site = ToolResult("ok", "s", {"final_url": "http://lab", "asked_url": "http://lab"})
        tools = fakes({"web_recon": site})
        run(tools)
        self.assertEqual(tools["whatweb"].calls, [{"scheme": "http"}])
        self.assertEqual(tools["nmap"].calls, [{"profile": "service"}])


class TestTarget(unittest.TestCase):
    def test_forms(self):
        t = parse_target("https://www.example.com:8443/app/")
        self.assertEqual((t.host, t.domain, t.port), ("www.example.com", "example.com", 8443))
        self.assertEqual(t.url("http"), "https://www.example.com:8443/app")
        self.assertEqual(t.hostport(), "www.example.com:8443")
        self.assertEqual(parse_target("lab").url("http"), "http://lab")
        self.assertEqual(parse_target("::1").url(), "https://[::1]")
        self.assertEqual(parse_target("http://lab:8080").hostport(), "lab:443")

    def test_not_an_option(self):
        for bad in ("-oN", "http://-x", "", "http://"):
            with self.assertRaises(ValueError):
                parse_target(bad)

    def test_url_target_reaches_host_tools_as_a_host(self):
        tools = default_tools()
        for name, tool in tools.items():
            command = tool.describe_command("https://lab.example.com/x")
            self.assertNotIn("{host", command, name)
            self.assertNotIn("{url", command, name)
            self.assertNotIn("{domain", command, name)
        self.assertEqual(tools["nmap"].describe_command("https://lab/x"), "nmap -Pn -F lab")


class TestCommandTool(unittest.TestCase):
    def _tool(self, code, **kw):
        return CommandTool("t", PY, ["-c", code], "d", **kw)

    def test_never_waits_for_the_keyboard(self):
        start = time.monotonic()
        r = self._tool("input('key? ')", timeout=20).run("lab")
        self.assertEqual(r.status, "ok" if r.data["stdout"].strip() else "error")
        self.assertLess(time.monotonic() - start, 15)

    def test_timeout_keeps_output_and_kills_children(self):
        code = ("import subprocess,sys,time;print('partial',flush=True);"
                "subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)']);"
                "time.sleep(60)")
        start = time.monotonic()
        r = self._tool(code, timeout=2).run("lab")
        self.assertLess(time.monotonic() - start, 15)
        self.assertEqual((r.status, r.error), ("error", "timeout"))
        self.assertIn("partial", r.data["stdout"])

    def test_strange_bytes_and_failed_command(self):
        r = self._tool("import sys;sys.stdout.buffer.write(b'ok \\xff\\xfe')").run("lab")
        self.assertEqual(r.status, "ok")
        r = self._tool("import sys;sys.exit('no such option')").run("lab")
        self.assertEqual(r.status, "error")

    def test_strict_exit_code(self):
        code = "import sys;print('wrong program');sys.exit(1)"
        self.assertEqual(self._tool(code).run("lab").status, "ok")
        self.assertEqual(self._tool(code, strict=True).run("lab").status, "error")

    def test_interrupt_stops_it_now(self):
        import threading
        t = self._tool("import time;time.sleep(60)", timeout=60)
        start = time.monotonic()
        threading.Timer(1, t.interrupt).start()
        self.assertEqual(t.run("lab").status, "error")
        self.assertLess(time.monotonic() - start, 15)

    def test_stdin_gets_the_target(self):
        r = self._tool("print(input())", stdin="{host}\n").run("https://lab/x")
        self.assertEqual(r.data["stdout"].strip(), "lab")


if __name__ == "__main__":
    unittest.main()
