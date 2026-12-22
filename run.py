"""Start the Lyka Realty Intelligence Portal: python run.py  (then open http://localhost:8765)"""
import os

from app import ai, connectors, db, ingest, seed, server

if __name__ == "__main__":
    db.init()
    if seed.run():
        print(f"First run: seeded users (password '{seed.DEFAULT_PW}'), sources, projects and events. Change passwords in Admin.")
    seed.upgrade_sources()
    seed.upgrade_projects()
    # Real time: feeds are checked every few minutes (unchanged feeds cost one tiny request) and every change is
    # pushed to open browsers at once over /api/stream.
    minutes = float(os.environ.get("LYKA_SYNC_MINUTES", "5"))
    if minutes > 0:
        ingest.start_scheduler(minutes)  # first sync runs immediately in the background
        print(f"News sync every {minutes:g} min.")
    # Social metrics refresh (needs your YouTube/Instagram credentials in Admin) and DLD transaction sync (open data, no key).
    connectors.start_schedulers(float(os.environ.get("LYKA_METRICS_MINUTES", "15")), float(os.environ.get("LYKA_DLD_HOURS", "1")))
    host, port = os.environ.get("LYKA_HOST", "127.0.0.1"), int(os.environ.get("PORT", "8765"))
    print(f"Lyka Intelligence Portal on http://{host}:{port}  (AI: {ai.engine_label()})")
    server.serve(host, port).serve_forever()
