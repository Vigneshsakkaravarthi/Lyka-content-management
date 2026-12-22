# Lyka Realty Intelligence Portal

Python standard library only (plus optional `anthropic`). Run: `python run.py` → http://localhost:8765. Tests: `python -m unittest discover tests` (offline).

## Rules
- Read `notes/HANDOFF.md` first, then `notes/INDEX.md` for anything else.
- No new dependencies without asking: the portal must keep running on the office PC with plain Python.
- Every change on the server must call `live.publish(kind, data)` so open browsers update (see `docs/TRD.md` section 7).
- News may only *suggest* project facts (news signals); a person applies them. Never auto-change a project status.
- Escape every server string with `esc()` before it reaches `innerHTML` in `static/app.js`.
- The live portal runs on a Windows PC behind a Cloudflare tunnel (`deploy/`). Changes here reach it only after a git push and a pull plus restart on that PC.
- Never commit `data/` (database, keys, uploads) or `.playwright-mcp/`.
