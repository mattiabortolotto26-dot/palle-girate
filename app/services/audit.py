from psycopg.types.json import Jsonb

from .. import clock


def log(cur, actor_id: int | None, action: str, entity: str, entity_id: int | None, details: dict) -> None:
    cur.execute(
        "INSERT INTO audit_log (at, actor_id, action, entity, entity_id, details) VALUES (%s, %s, %s, %s, %s, %s)",
        (clock.now(), actor_id, action, entity, entity_id, Jsonb(details)),
    )
