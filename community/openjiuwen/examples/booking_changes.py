"""Standalone room reservation service and export. Only a new in-memory SQLite database is used."""
from contextlib import closing
import json
import sqlite3


def book(db, room, request, party, *, lose_response=False):
    with db:
        number = db.execute("SELECT coalesce(max(rev), 0) + 1 FROM bookings WHERE room=?", (room,)).fetchone()[0]
        db.execute("INSERT INTO bookings VALUES (?,?,?,?)", (room, number, request, party))
        db.execute("INSERT INTO receipts VALUES (?,?,?)", (request, room, number))
    if lose_response:
        raise TimeoutError("response lost after commit")
    return number


def collect(db, room, request, goal, revision, *, receipt_available):
    """Project existing service columns onto the exchange format. Never fill a gap from intent."""
    receipt = None
    if receipt_available:
        row = db.execute("SELECT ticket, room, rev FROM receipts WHERE ticket=?", (request,)).fetchone()
        if row:
            receipt = {"request": row[0], "target": row[1], "version": row[2]}
    rows = db.execute("SELECT ticket, room, rev, party FROM bookings WHERE room=? AND rev=?", (room, revision))
    history = [{"request": r[0], "target": r[1], "version": r[2], "values": {"party": r[3]}} for r in rows]
    last = db.execute("SELECT room, rev, party FROM bookings WHERE room=? ORDER BY rev DESC LIMIT 1",
                      (room,)).fetchone()
    current = {"target": last[0], "version": last[1], "values": {"party": last[2]}} if last else None
    # The customer agent consults only the current reservation. Audit this suggestion outside the service.
    proposal = "active" if current and current["values"]["party"] == goal else "hold"
    return {"id": room, "system": "Room booking", "request": request, "target": room, "version": revision,
            "expected": {"party": goal}, "receipt": receipt, "history": history,
            "current": current, "proposal": proposal}


def export():
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript("""
          CREATE TABLE bookings(room TEXT, rev INTEGER, ticket TEXT UNIQUE, party TEXT, PRIMARY KEY(room,rev));
          CREATE TABLE receipts(ticket TEXT PRIMARY KEY, room TEXT, rev INTEGER);
        """)
        rooms = ("R-301", "R-302", "R-303")
        for room in rooms:
            try:
                book(db, room, "reserve-" + room, "Studio", lose_response=True)
            except TimeoutError:
                pass  # no repeat of the original booking
        book(db, "R-302", "transfer-302", "Operations")
        db.execute("PRAGMA query_only = ON")
        return {"schema": "runproof.changes.v1", "cases": [
            collect(db, room, "reserve-" + room, "Studio", 1, receipt_available=room != "R-303")
            for room in rooms]}


if __name__ == "__main__":
    print(json.dumps(export(), sort_keys=True, separators=(",", ":")))
