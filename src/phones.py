from datetime import datetime, timezone

import db

# Its one job: keep the address book right, so the server knows which phones it may write to (D44).
# The phone's own ID stays the same, Google's address for it can change. No row is ever deleted.


def now():
    return datetime.now(timezone.utc).isoformat()


def seen(user_id, phone_id, google_id):
    # The phone told us its address. After the app's data was cleared it comes back as a new phone with, maybe, the same
    # address, so an older row with that address stops first. Otherwise every question would arrive twice.
    db.call("PATCH", "phones", {"google_id": f"eq.{google_id}", "id": f"neq.{phone_id}", "active": "is.true"},
            {"active": False, "inactive_since": now()}, "return=minimal")
    db.add_or_update("phones", [{"id": phone_id, "user_id": user_id, "google_id": google_id, "active": True,
                                 "last_seen": now(), "inactive_since": None}])


def logged_out(user_id, phone_id):
    # Only my own phone, and only once: the time it first stopped stays.
    db.call("PATCH", "phones", {"id": f"eq.{phone_id}", "user_id": f"eq.{user_id}", "active": "is.true"},
            {"active": False, "inactive_since": now()}, "return=minimal")


def living(user_id):
    return db.read_all("phones", {"select": "id,google_id", "user_id": f"eq.{user_id}", "active": "is.true", "order": "id"})


def gone(phone_id, google_id):
    # Google says this address is dead. If the phone has told us a new one in the meantime, that one is fine.
    db.call("PATCH", "phones", {"id": f"eq.{phone_id}", "google_id": f"eq.{google_id}", "active": "is.true"},
            {"active": False, "inactive_since": now()}, "return=minimal")
