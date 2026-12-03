"""Comandi di gestione.

    python -m app.cli init-db            # ricrea lo schema (CANCELLA i dati)
    python -m app.cli ensure-db          # crea lo schema solo se manca (sicuro in produzione)
    python -m app.cli seed-if-empty      # come ensure-db, ma con dati di prova (demo)
    python -m app.cli seed               # init-db + dati di prova
    python -m app.cli create-admin --email x@y.it --first Nome --last Cognome
    python -m app.cli export-openapi docs/openapi.json
"""
import argparse
import json
import sys

from . import db
from .config import settings


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m app.cli")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init-db")
    sub.add_parser("ensure-db")
    sub.add_parser("seed-if-empty")
    sub.add_parser("seed")
    ca = sub.add_parser("create-admin")
    ca.add_argument("--email", required=True)
    ca.add_argument("--first", required=True)
    ca.add_argument("--last", required=True)
    ca.add_argument("--base-url", default=settings.public_base_url or "http://localhost:8000")
    eo = sub.add_parser("export-openapi")
    eo.add_argument("path")
    a = p.parse_args(argv)

    if a.cmd in ("ensure-db", "seed-if-empty"):
        import psycopg
        with psycopg.connect(settings.database_url) as conn:
            exists = conn.execute("SELECT to_regclass('public.bookings') IS NOT NULL").fetchone()[0]
        if exists:
            print("Schema già presente: nessuna modifica.")
            db.close_pool()
            return 0
        a.cmd = "seed" if a.cmd == "seed-if-empty" else "init-db"
    if a.cmd in ("init-db", "seed"):
        db.reset_schema()
        print("Schema creato.")
        if a.cmd == "seed":
            from . import seed
            r = seed.run()
            base = settings.public_base_url or "http://localhost:8000"
            print(f"  Admin:  {r['admin'][0]} / {r['admin'][1]}")
            print(f"  Soci:   password comune {r['password']}")
            print(f"  Link di attivazione di Tony Melchiorre: {base}/#/attiva/{r['tony_token']}")
    elif a.cmd == "create-admin":
        from .services import members
        with db.tx() as cur:
            r = members.create_member(cur, first_name=a.first, last_name=a.last, email=a.email,
                                      phone=None, actor_id=None, role="admin")
        print("Amministratore creato. Link monouso per impostare la password:")
        print(members.activation_url(r["token"], a.base_url))
    elif a.cmd == "export-openapi":
        from .main import app
        with open(a.path, "w", encoding="utf-8") as f:
            json.dump(app.openapi(), f, ensure_ascii=False, indent=2)
        print(f"OpenAPI scritto in {a.path}")
    db.close_pool()
    return 0


if __name__ == "__main__":
    sys.exit(main())
