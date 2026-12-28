<div align="center">

```
  ██████╗  ██████╗ ██████╗ ██╗   ██╗               o
  ██╔══██╗██╔═══██╗██╔══██╗╚██╗ ██╔╝     |\    .-'''-. o
  ██║  ██║██║   ██║██████╔╝ ╚████╔╝      | \  /  )))  \
  ██║  ██║██║   ██║██╔══██╗  ╚██╔╝       |  >|  )))  o >
  ██████╔╝╚██████╔╝██║  ██║   ██║        | /  \  )))  /
  ╚═════╝  ╚═════╝ ╚═╝  ╚═╝   ╚═╝        |/    '-...-'
```

### `[ LLM-driven penetration testing framework ]`

![python](https://img.shields.io/badge/python-3.8%2B-00ffd5?style=flat-square&logo=python&logoColor=black)
![license](https://img.shields.io/badge/license-MIT-39ff14?style=flat-square)
![use](https://img.shields.io/badge/use-authorized%20targets%20only-ff0033?style=flat-square)

</div>

---

> ```
> ╔══════════════════════════════════════════════════════════════╗
> ║  [!] AUTHORIZED USE ONLY                                      ║
> ║  Use DORY ONLY on systems you have explicit permission for:   ║
> ║  your own, labs, CTFs, bug bounty within their scope.         ║
> ║  Using it on third-party systems without permission is illegal.║
> ╚══════════════════════════════════════════════════════════════╝
> ```

## See it run

<p align="center">
  <img src="docs/demo/dory-hud.gif" alt="The DORY live HUD: the run's terminal in the middle, agent loop, active module, attack surface and evidence store around it" width="900">
</p>

That's the **live HUD**: when you start an agent from `python -m dory` (options
1, 2 and 3), the run opens in this full-screen interface. The run's terminal sits
on the left and the panels around it update as the agent works:

- **AGENT LOOP**: DECIDE, EXECUTE and EVIDENCE light up one at a time, step by step;
- **ACTIVE MODULE**: the tool the brain picked and the exact command it runs;
- **ATTACK SURFACE**: open ports, web paths, TLS and HTTP, added as they're found
  (paths worth a closer look are highlighted);
- **EVIDENCE STORE**: evidence and run counters, read from `dory.db`.

It plays sound effects too: a low beat underneath, blips when the brain decides,
key ticks when a command starts, a chime when evidence is saved. It's all
generated in code with the standard library (no audio files, no dependencies).
Mute it with `--mute` or `DORY_SOUND=0`, keep the effects without the beat with
`DORY_MUSIC=0`, skip the HUD with `--no-hud` or `DORY_NO_HUD=1`. The terminal
needs to be at least 110×36 (a maximized window is fine). One run straight into
the HUD: `python -m dory.hud <target>`.

### The HUD in red: offensive mode

<p align="center">
  <img src="docs/demo/dory-hud-red.gif" alt="The DORY HUD in red, with the OFFENSIVE MODE badge and the authorization shown under the header" width="900">
</p>

When you confirm an offensive run, the whole HUD turns **red**: a blinking
`OFFENSIVE MODE` badge appears at the top, and the line under it says why the
target is authorized. Recon started from the menu always keeps the normal colors,
and DORY never moves from recon to attack without your yes
([how it works](#recon-then-offensive-only-when-you-say-so)).

The clip is from an earlier version, on my own machine (`127.0.0.1`): it
shows the red theme during a recon run authorized by a scope file. Today the menu
keeps recon in the normal colors; only `python -m dory.hud <target>` still goes
red that way, with `DORY_OFFENSIVE=1` and the target in the scope file.

The plain version, without the HUD:

<p align="center">
  <img src="docs/demo/dory-demo-run.gif" alt="A full DORY run in the terminal: menu, rule-based agent, web recon, nmap, report" width="820">
</p>

A real, unedited run against my own practice box on `127.0.0.1` (Apache + SSH):
`web_recon` gets HTTPS 200 and Apache/2.4.58, `nmap` finds ports 22, 80 and 443 open,
the agent stops and the evidence goes into a Markdown report. The agent run itself
took about 0.1 s because it's localhost; a real remote host takes seconds to minutes.

This run uses the free **rule-based brain** (offline, no API key), so the plan is
fixed if/then rules. Plug in an LLM (any provider, or a local model through Ollama or
LM Studio) and the model reads the evidence, picks the next tool and its parameters
and explains every step: that's the smarter mode, and it isn't shown in this clip.

## What DORY is

**DORY** is a penetration testing framework with a swappable "brain". You give
it an objective on an **authorized** target; it picks the right tools, actually
runs them and saves every result as **verifiable evidence**, repeating the loop
until it has a full picture. You can use it three ways:

- as an **autonomous agent** that decides the next step on its own;
- as a **toolbox**, running a single tool at a time;
- as a **platform**, because adding a new tool is one line of code.

It's written in **Python**, runs on the standard library alone (a single
dependency, `certifi`), and needs nothing exotic installed to get started.

## How it works

```
  Objective ─▶ BRAIN (decides) ─▶ TOOL (real action) ─▶ EVIDENCE (saved)
                   ▲                                          │
                   └──────────── observe and repeat ◀─────────┘
```

The loop is always the same: the brain looks at the evidence collected so far
and decides what to do, the tool runs the action, the evidence is saved, and it
starts over. When the brain reckons it understands enough, it stops and writes
a conclusion.

## DORY's pieces

**The brain** (`dory/brain/`) decides the next step. Three versions, same
interface, swapped without touching the rest:

- `fake` — tries every tool in turn (good for testing the loop);
- `dory` — DORY's own rules: one `if` for each of the 62 catalog tools, read from the evidence (e.g. "if I find WordPress, run wpscan"), free and model-free;
- `llm` — a real LLM reasons like a pentester, picks tools **and** params and decides when to stop.

The rules are a table in `dory/brain/dory_brain.py`, one line per tool, and they
ask about plain facts taken from the evidence (`dory/brain/facts.py`): open
ports, CMS, HTTPS, firewall... A tool only starts when the evidence gives it a
reason. Tools that do the same job take turns: if the first one works the others
stay on the bench, if it fails or isn't installed the next one steps in. The run
ends when no rule has anything left to check, and the conclusion names the tools
that would have been useful but aren't installed.

The model hook-up lives in `dory/llm/`: it works with **any LLM** — Claude,
OpenAI, Gemini, Groq, OpenRouter, Mistral, DeepSeek, Together, or **locally and
for free** with Ollama, LM Studio or llama.cpp. Every model answer is
**validated** before it runs (`dory/brain/validate.py`): if it's wrong, DORY
asks it to fix itself. Configure it with arguments, the `DORY_LLM_*` variables,
or a `dory-llm.json` file.

**The tools** (`dory/tools/`) are the real actions. **60+ recon and enumeration
tools**: 3 written in Python (read-only, always run) and many external commands
(nmap, nuclei, whatweb, subfinder, nikto, sslscan, enum4linux…) wrapped safely.
If a command isn't installed, DORY skips it without breaking. The brain never
writes free-form commands: it can only choose among "profiles" we define, so no
surprises.

**The evidence** (`dory/evidence.py`, `dory/db.py`). Every action becomes a
piece of evidence with all the context (what, against what, when, raw output).
Two ways to save it, same interface:

- **JSONL file** — one piece per line, easy to read by hand;
- **SQLite database** — queryable ("every run on this host", "how many
  errors?") and shared across several agents.

**The HUD** (`dory/hud/`) is the live terminal interface: it hooks into the
agent's events (`Agent(on_event=...)`) so every panel shows the real run. Plain
ANSI codes and the standard library only, works on Windows Terminal, macOS and
Linux terminals.

**The report** (`dory/report.py`) turns a run's evidence into a readable
**Markdown** document — summary up top, then the detail of each action — from a
file or from the database.

**The web dashboard** (`dory/web/`) shows everything in the browser: the list of
runs, the evidence detail, the report. It's **read-only** and runs on your
machine only (`127.0.0.1`).

**The multi-agent** (`dory/multi.py`) launches several agents in parallel over
several targets, each with its own run in the same database.

**The sandbox** (`dory/sandbox/`) runs commands with the best isolation
available — bubblewrap, then firejail, then CPU/memory limits — and **always**
tells you which it used, without faking security that isn't there.

**The offensive modules** (`dory/offensive/`) are the "active" part (brute-force,
injection) and sit behind a double lock: see the security section.

## Quick start (just Python)

```bash
pip install -r requirements.txt

# banner + interactive menu: type the number and press enter
python -m dory

# a single tool
python examples/run_tool.py web_recon scanme.nmap.org
python examples/run_tool.py nmap scanme.nmap.org profile=service

# the autonomous agent (rule-based brain, free)
python examples/run_agent_rules.py scanme.nmap.org

# Markdown report from the last run
python examples/make_report.py
```

The `python -m dory` menu does the same things without you remembering the
commands: fake, rule-based or LLM agent, a single tool, the list of installed
tools, LLM providers, report and dashboard. Before touching a target it asks for
it and wants confirmation that you're authorized. Runs end up in `dory.db`. If
the input isn't a terminal (script, CI) or with `DORY_NO_MENU=1` it just prints
the list of commands.

> `scanme.nmap.org` is the host the Nmap project provides on purpose for
> testing. `127.0.0.1` (your machine) is fine too. Don't scan third-party hosts
> without authorization.

On startup DORY prints its banner. If it bothers you (logs, scripts, CI) turn
it off with `DORY_NO_BANNER=1`; with `NO_COLOR=1` it stays but without colors.

### With an LLM brain

```bash
python -m dory.llm providers              # list the supported providers

# local model via Ollama / LM Studio (no key, free)
python examples/run_agent_llm.py scanme.nmap.org --provider ollama --model llama3.1
```

Instead of arguments you can use the `DORY_LLM_PROVIDER`, `DORY_LLM_MODEL`,
`DORY_LLM_URL`, `DORY_LLM_KEY` variables, or copy `dory-llm.example.json` to
`dory-llm.json` (git-ignored: no keys in the repo). Check the connection with
`python -m dory.llm check`.

### Evidence in a database + web dashboard

```bash
# save evidence in SQLite instead of JSONL files
python examples/run_agent_db.py scanme.nmap.org

# open the dashboard (read-only, your machine only)
python -m dory.web --db dory.db        # then go to http://127.0.0.1:8787

# Markdown report straight from the database
python examples/make_report_db.py
```

### Several agents in parallel

```bash
python examples/run_multi_agent.py scanme.nmap.org 127.0.0.1 example.com
```

## With Docker (tools included, isolated)

```bash
docker build -t dory .
docker run --rm -v "${PWD}/evidence:/dory/evidence" dory examples/run_agent_rules.py scanme.nmap.org
```

## Adding a tool

One line in `dory/tools/catalog.py`:

```python
CommandTool("whatweb", "whatweb", ["{url}"], "Identifies web technologies.")
```

`{url}`, `{host}`, `{domain}`, `{hostport}` and `{ip}` are filled in from the
target, whatever form it was typed in. Then give it its `if` in
`dory/brain/dory_brain.py`:

```python
Rule("whatweb", lambda f: f.web, "The site answers: identifying its technologies."),
```

## Security: how DORY stays a legitimate tool

DORY is meant for **authorized** pentesting, and the code enforces it, not just
the docs:

- **The automatic catalog does recon only.** No brute-force, injection or
  exploits among the tools the agent can launch on its own.
- **No free-form commands.** External tools run as a list of arguments (never a
  shell), and the brain can only pick from predefined profiles.
- **The offensive modules are opt-in with two locks.** Brute-force and injection
  (`dory/offensive/`) only start if:
  1. you explicitly opt in with `DORY_OFFENSIVE=1`, **and**
  2. the target is authorized: either a **manual confirmation** after the scan
     (the recommended way, see below) or a line in a **scope** file
     (`dory-scope.txt`): host, domain or network you're authorized for.

  Without both, they refuse to start. How to turn them on: next section.

## Recon, then offensive, only when you say so

This is the normal way to reach the offensive modules, and it keeps a person in
the loop.

1. **Run a recon agent** (menu option `1` or `2`) as usual. It only ever uses the
   recon catalog.
2. **DORY shows you what it found** — open ports and services, pages, TLS — and,
   if offensive mode is turned on (`DORY_OFFENSIVE=1`), which attack tools would
   fit.
3. **It asks you to confirm.** Nothing happens until you say yes. Your
   confirmation authorizes *exactly that target* for *that run* — it takes the
   place of the scope file, so you don't have to write one.
4. **Only then** DORY starts the offensive container by itself and runs the
   attack tools inside it, and the HUD turns **red** (`OFFENSIVE MODE`).

Docker Desktop has to be installed and running; the rest is automatic. On your
yes, DORY checks that Docker is running, builds the image the first time (a few minutes, once),
and runs the attack inside the container. If Docker isn't installed or isn't
running — and there's no local sandbox either — DORY stops with a clear message
and attacks nothing. **DORY never attacks outside an isolated environment, and
never without your explicit confirmation.**

The offensive image ships 17 modules covering the main attack classes —
injection (`sqlmap`, `ghauri`, `commix`, `sstimap`, `dalfox`, `crlfuzz`),
active web scanning (`nuclei-dast`, `nuclei-cve`, `wfuzz`), CMS exploitation
(`cmsmap`), credentials (`hydra`, `medusa`, `patator`, `nxc`), APIs
(`jwt_tool`) and infrastructure (`subzy`, `git-dumper`). The binaries are
pulled in at build time (apt, pip, or prebuilt releases); if any tool isn't
there, DORY just skips it and moves on.

## Offensive mode, the checks in full

**What it's for.** Recon *looks* at a target: open ports, pages, certificates.
The offensive modules *test* it, to check whether a weakness is really there:
SQL/command/template injection, XSS, CRLF, active web scans, CMS and
credential checks, and more (17 modules in all). That can cause trouble on the
other side, so use them **only on systems you own or have written permission
to test**.

**What has to be true before one starts:**

| Check | How you pass it | If it's missing |
|---|---|---|
| 1. You turned it on | `DORY_OFFENSIVE=1` | blocked |
| 2. The target is authorized | you confirmed it after the scan, or it's in `dory-scope.txt` | blocked |
| 3. There's a sandbox | the Docker container (started for you), or a local Linux/macOS sandbox | blocked |

The **sandbox** is a fence around the program: if it misbehaves, the damage stays
inside. With the recon → confirm flow above, the fence is the Docker container,
which DORY starts for you. If you run the offensive example by hand instead, DORY
uses the best local one that works: bubblewrap, then firejail, then plain
CPU/memory limits (the weakest: they don't isolate files or network). Plain
Windows has none of these local ones, so there you need Docker — which the
confirm flow uses automatically.

### Running the offensive example by hand

If you'd rather not go through the menu, you can still run it manually with a
scope file.

**1. Write your scope file**, one authorized host, domain or network per line:

```bash
cp dory-scope.example.txt dory-scope.txt
```

**2a. On Windows (or anywhere), with Docker.** Start Docker Desktop, then:

```bash
docker build -f Dockerfile.offensive -t dory-offensive .
docker run --rm -it -e DORY_OFFENSIVE=1 -v "${PWD}/dory-scope.txt:/dory/dory-scope.txt:ro" dory-offensive examples/run_offensive.py <host-in-scope>
```

Inside a container `localhost` is the container itself, not your computer.

**2b. On Linux or macOS, without Docker:**

```bash
export DORY_OFFENSIVE=1
python examples/run_offensive.py <host-in-scope>
```

The example prints each check, then tries `sqlmap` with its most cautious profile.
If something is missing you get `status=blocked` and the reason.

**In the HUD**, a target that passes the first two checks turns everything red.
It's a warning light: the agents in the menu still use the recon catalog only.

## Tests

```bash
python -m unittest discover -s tests -v
```

## License

MIT — see [LICENSE](LICENSE).
