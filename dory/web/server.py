"""Dashboard web di DORY (sola lettura).

Mostra in un browser le run salvate nel database SQLite: elenco delle run,
dettaglio delle prove di ogni run e il report Markdown. Usa solo la libreria
standard (`http.server`), nessun framework.

SICUREZZA:
  - e' in SOLA LETTURA: nessun endpoint lancia strumenti o modifica dati;
  - si lega di default a 127.0.0.1 (solo il tuo computer), non alla rete;
  - i dati delle prove vengono sempre "escapati" in HTML (niente XSS dal report);
  - le query al database usano parametri (niente SQL injection dal run_id).

Avvio:  python -m dory.web --db dory.db --port 8787
"""
from __future__ import annotations

import html
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlparse

from .. import db, report

CSS = """
:root{--bg:#0a0e14;--panel:#11161f;--line:#1e2a38;--fg:#cfe8df;--dim:#6b8299;
--accent:#00ff9c;--err:#ff5c7a;--ok:#00ff9c;}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);
font-family:'JetBrains Mono',ui-monospace,SFMono-Regular,Menlo,monospace;font-size:14px}
a{color:var(--accent);text-decoration:none}a:hover{text-decoration:underline}
header{padding:18px 24px;border-bottom:1px solid var(--line);
background:linear-gradient(180deg,#0d131c,#0a0e14)}
header h1{margin:0;font-size:20px;letter-spacing:2px}
header h1 .c{color:var(--accent)}
header .sub{color:var(--dim);font-size:12px;margin-top:4px}
main{padding:24px;max-width:1100px;margin:0 auto}
.warn{border:1px solid var(--err);color:var(--err);padding:8px 12px;border-radius:6px;
margin-bottom:20px;font-size:12px}
table{width:100%;border-collapse:collapse;margin-top:8px}
th,td{text-align:left;padding:9px 12px;border-bottom:1px solid var(--line);
vertical-align:top}
th{color:var(--dim);font-weight:600;text-transform:uppercase;font-size:11px;letter-spacing:1px}
tr:hover td{background:var(--panel)}
.badge{display:inline-block;padding:1px 8px;border-radius:10px;font-size:11px}
.ok{background:rgba(0,255,156,.12);color:var(--ok)}
.err{background:rgba(255,92,122,.12);color:var(--err)}
.blocked{background:rgba(255,196,0,.14);color:#ffc400}
.card{background:var(--panel);border:1px solid var(--line);border-radius:8px;
padding:14px 16px;margin-bottom:14px}
.k{color:var(--dim)}
pre{background:#060a10;border:1px solid var(--line);border-radius:6px;padding:12px;
overflow:auto;white-space:pre-wrap;word-break:break-word;color:#9fe0c7}
.crumbs{color:var(--dim);margin-bottom:16px;font-size:12px}
footer{color:var(--dim);text-align:center;padding:24px;font-size:11px}
"""

PAGE = """<!doctype html><html lang="it"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><style>{css}</style></head><body>
<header><h1>&gt; DORY<span class="c">_</span>dashboard</h1>
<div class="sub">prove di pentest · solo per test autorizzati</div></header>
<main>{body}</main>
<footer>DORY — uso consentito solo su sistemi di cui hai l'autorizzazione.</footer>
</body></html>"""


def _esc(x: object) -> str:
    return html.escape(str(x if x is not None else ""))


def _badge(status: str) -> str:
    cls = {"ok": "ok", "blocked": "blocked"}.get(status, "err")
    return f'<span class="badge {cls}">{_esc(status or "?")}</span>'


def render_runs(db_path: str) -> str:
    runs = db.list_runs(db_path)
    if not runs:
        return ('<div class="card">Nessuna run nel database. Lancia un agente con uno '
                'store SQLite (vedi examples/run_agent_db.py) e ricarica.</div>')
    rows = []
    for r in runs:
        rid = _esc(r["run_id"])
        rows.append(
            f'<tr><td><a href="/run/{rid}">{rid}</a></td>'
            f'<td>{_esc(r.get("target"))}</td>'
            f'<td>{_esc(r.get("objective"))}</td>'
            f'<td>{r.get("n_ok",0)}/{r.get("n_evidence",0)}</td>'
            f'<td>{_esc(r.get("started_at"))}</td></tr>')
    return ("<h2>Run</h2><table><tr><th>run</th><th>bersaglio</th><th>obiettivo</th>"
            "<th>prove ok</th><th>inizio</th></tr>" + "".join(rows) + "</table>")


def render_run(db_path: str, run_id: str) -> str:
    run = db.get_run(db_path, run_id)
    if not run:
        return '<div class="card">Run non trovata.</div>'
    items = db.load_evidence(db_path, run_id)
    head = (
        '<div class="crumbs"><a href="/">run</a> / ' + _esc(run_id) + '</div>'
        '<div class="card">'
        f'<div><span class="k">bersaglio:</span> {_esc(run.get("target"))}</div>'
        f'<div><span class="k">obiettivo:</span> {_esc(run.get("objective"))}</div>'
        f'<div><span class="k">conclusione:</span> {_esc(run.get("conclusion")) or "—"}</div>'
        f'<div style="margin-top:8px"><a href="/report/{_esc(run_id)}">» report Markdown</a></div>'
        '</div>')
    rows = []
    for i, e in enumerate(items, 1):
        params = _esc(json.dumps(e.get("params", {}), ensure_ascii=False)) if e.get("params") else ""
        rows.append(
            f'<tr><td>{i}</td><td>{_badge(e.get("status"))}</td>'
            f'<td>{_esc(e.get("tool"))}</td>'
            f'<td>{_esc(e.get("summary"))}'
            + (f'<br><span class="k">{params}</span>' if params else "")
            + (f'<br><span class="err">{_esc(e.get("error"))}</span>' if e.get("error") else "")
            + '</td></tr>')
    table = ("<h2>Prove</h2><table><tr><th>#</th><th>esito</th><th>strumento</th>"
             "<th>riassunto</th></tr>" + "".join(rows) + "</table>")
    return head + table


def render_report(db_path: str, run_id: str) -> str:
    if not db.get_run(db_path, run_id):
        return '<div class="card">Run non trovata.</div>'
    md = report.build_markdown_from_db(db_path, run_id)
    return (f'<div class="crumbs"><a href="/">run</a> / '
            f'<a href="/run/{_esc(run_id)}">{_esc(run_id)}</a> / report</div>'
            f'<pre>{_esc(md)}</pre>')


def make_handler(db_path: str):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, body: str, ctype: str = "text/html; charset=utf-8",
                  code: int = 200) -> None:
            data = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)

        def _html(self, title: str, body: str, code: int = 200) -> None:
            self._send(PAGE.format(title=_esc(title), css=CSS, body=body), code=code)

        def do_GET(self) -> None:  # noqa: N802 (nome imposto da http.server)
            path = unquote(urlparse(self.path).path)
            try:
                if path == "/":
                    self._html("DORY dashboard", render_runs(db_path))
                elif path == "/api/runs":
                    self._send(json.dumps(db.list_runs(db_path), ensure_ascii=False),
                               "application/json; charset=utf-8")
                elif path.startswith("/run/"):
                    rid = path[len("/run/"):]
                    self._html(f"DORY · {rid}", render_run(db_path, rid))
                elif path.startswith("/api/run/"):
                    rid = path[len("/api/run/"):]
                    payload = {"run": db.get_run(db_path, rid),
                               "evidence": db.load_evidence(db_path, rid)}
                    self._send(json.dumps(payload, ensure_ascii=False),
                               "application/json; charset=utf-8")
                elif path.startswith("/report/"):
                    rid = path[len("/report/"):]
                    self._html(f"DORY · report {rid}", render_report(db_path, rid))
                else:
                    self._html("Non trovato", '<div class="card">Pagina non trovata.</div>', 404)
            except Exception as e:  # non esporre stack trace
                self._html("Errore", f'<div class="card">Errore interno: {_esc(type(e).__name__)}</div>', 500)

        def log_message(self, *args) -> None:  # silenzia il log di default
            pass

    return Handler


def serve(db_path: str = "dory.db", host: str = "127.0.0.1", port: int = 8787) -> None:
    handler = make_handler(db_path)
    httpd = ThreadingHTTPServer((host, port), handler)
    print(f"[DORY] dashboard su http://{host}:{port}  (database: {db_path})")
    print("[DORY] sola lettura · solo per test autorizzati · CTRL+C per fermare")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n[DORY] dashboard fermata.")
    finally:
        httpd.server_close()
