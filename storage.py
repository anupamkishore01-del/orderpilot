"""Offline order snapshots, read-only policy retrieval and a separate review log."""

import csv
import json
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parent
LOCAL = ROOT / ".local"
DEMO_DATE = date(2026, 6, 15)


def import_olist(source, target):
    """Create a new minimal snapshot. Never copy customer IDs or addresses."""
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    with Path(source).open(encoding="utf-8-sig", newline="") as handle:
        rows = csv.DictReader(handle)
        fields = [
            "order_id",
            "order_status",
            "order_estimated_delivery_date",
            "order_delivered_customer_date",
        ]
        if not set(fields).issubset(rows.fieldnames or []):
            raise ValueError(
                "Expected the Olist orders CSV with status and delivery fields"
            )
        target.touch(exist_ok=False)
        try:
            with closing(sqlite3.connect(target)) as con, con:
                con.execute(
                    "CREATE TABLE orders(order_id TEXT PRIMARY KEY, status TEXT, estimated_date TEXT, delivered_date TEXT)"
                )
                con.executemany(
                    "INSERT INTO orders VALUES(?,?,?,?)",
                    (
                        (
                            row[fields[0]].lower(),
                            row[fields[1]],
                            row[fields[2]][:10],
                            row[fields[3]][:10] or None,
                        )
                        for row in rows
                    ),
                )
                count = con.execute("SELECT count(*) FROM orders").fetchone()[0]
                if not count:
                    raise ValueError("No orders in the input file")
                return count
        except Exception:
            target.unlink(missing_ok=True)
            raise


def get_order(order_id, snapshot=None):
    uri = Path(snapshot).resolve().as_uri() + "?mode=ro" if snapshot else ":memory:"
    with closing(sqlite3.connect(uri, uri=True)) as con:
        if not snapshot:
            con.execute(
                "CREATE TABLE orders(order_id TEXT PRIMARY KEY, status TEXT, estimated_date TEXT, delivered_date TEXT)"
            )
            con.executemany(
                "INSERT INTO orders VALUES(:order_id,:status,:estimated_date,:delivered_date)",
                json.loads((ROOT / "orders.json").read_text()),
            )
        con.execute("PRAGMA query_only=ON")
        con.row_factory = sqlite3.Row
        row = con.execute(
            "SELECT status, estimated_date, delivered_date FROM orders WHERE order_id=?",
            (order_id,),
        ).fetchone()
        return dict(row) if row else None


def retrieve_policy(query, path=ROOT / "policies.json"):
    """Rank policy passages using SQLite FTS5 BM25. Only internal search terms enter MATCH."""
    passages = json.loads(Path(path).read_text(encoding="utf-8"))
    with closing(sqlite3.connect(":memory:")) as con:
        con.execute("CREATE VIRTUAL TABLE docs USING fts5(terms, title, text)")
        con.executemany("INSERT INTO docs VALUES(:terms, :title, :text)", passages)
        best = con.execute(
            "SELECT rowid FROM docs WHERE docs MATCH ? ORDER BY bm25(docs,5,2,1), rowid LIMIT 1",
            (" OR ".join(query.split()),),
        ).fetchone()
        return passages[best[0] - 1] if best else None


def enqueue(result, path=LOCAL / "review.sqlite"):
    """Save the minimum routing record. Tickets and contact info stay out of the queue."""
    path.parent.mkdir(parents=True, exist_ok=True)
    ref = uuid4().hex
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS review(ref TEXT PRIMARY KEY, created TEXT DEFAULT CURRENT_TIMESTAMP, order_id TEXT, reason TEXT, policy TEXT)"
        )
        db.execute(
            "INSERT INTO review(ref,order_id,reason,policy) VALUES (?,?,?,?)",
            (ref, result.get("order_id"), result["reason"], result.get("policy")),
        )
    return ref


def reviews(path=LOCAL / "review.sqlite"):
    if not path.exists():
        return []
    with closing(sqlite3.connect(path)) as db:
        db.row_factory = sqlite3.Row
        return [
            dict(row)
            for row in db.execute("SELECT * FROM review ORDER BY rowid DESC LIMIT 50")
        ]
