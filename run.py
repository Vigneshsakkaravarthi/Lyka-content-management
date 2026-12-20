"""Start the Lyka Reality Intelligence Portal: python run.py  (then open http://localhost:8765)"""
import os

from app import ai, connectors, db, ingest, seed, server

if __name__ == "__main__":
    db.init()
    if seed.run():
        print(f"First run: seeded users (password '{seed.DEFAULT_PW}'), sources, projects and events. Change passwords in Admin.")
    seed.upgrade_sources()
    minutes = int(os.environ.get("LYKA_SYNC_MINUTES", "30"))
    if minutes > 0:
        ingest.start_scheduler(minutes)  # first sync runs immediately in the background
        print(f"News sync every {minutes} min.")
    # Social metrics refresh and DLD transaction sync (only act once you configure credentials in Admin).
    connectors.start_schedulers(int(os.environ.get("LYKA_METRICS_MINUTES", "60")), int(os.environ.get("LYKA_DLD_HOURS", "12")))
    host, port = os.environ.get("LYKA_HOST", "127.0.0.1"), int(os.environ.get("PORT", "8765"))
    print(f"Lyka Intelligence Portal on http://{host}:{port}  (AI: {ai.engine_label()})")
    server.serve(host, port).serve_forever()
