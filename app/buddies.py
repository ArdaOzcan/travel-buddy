# Find buddies   Owner: Mert Yaşar
# For each upcoming trip of the user: everyone else who goes to the same destination on
# overlapping dates (public trips, not suspended), with the match state between the two trips,
# so a match can be requested, cancelled or opened from one page.

from flask import Blueprint, render_template, session

from .auth import login_required
from .db import get_db_connection
from .trips import _get_match_state

buddies_bp = Blueprint("buddies", __name__)

PER_TRIP_LIMIT = 50  # travelers shown per trip (busy cities can have hundreds)

MY_TRIPS_SQL = """
SELECT t.trip_id, t.destination_id, t.start_date, t.end_date,
       d.name AS city, c.name AS country
FROM Trip t
JOIN Destination d ON d.destination_id = t.destination_id
JOIN Country c     ON c.country_id = d.country_id
WHERE t.user_id = %(uid)s
  AND t.end_date >= CURRENT_DATE
ORDER BY t.start_date;
"""

BUDDIES_SQL = """
WITH my_trips AS (
    SELECT trip_id, destination_id, start_date, end_date
    FROM Trip
    WHERE user_id = %(uid)s
      AND end_date >= CURRENT_DATE
),
candidates AS (
    SELECT mt.trip_id AS my_trip_id,
           ot.trip_id AS their_trip_id,
           ot.user_id AS their_user_id,
           ot.start_date,
           ot.end_date,
           ot.travel_style,
           LEAST(mt.end_date, ot.end_date) - GREATEST(mt.start_date, ot.start_date) + 1 AS overlap_days,
           sent.status AS sent_status,          -- my trip asked their trip
           inc.status  AS incoming_status,      -- their trip asked my trip
           COALESCE(sent.match_id, inc.match_id) AS match_id,
           (SELECT COUNT(*)
            FROM UserInterest theirs
            JOIN UserInterest mine ON mine.interest_id = theirs.interest_id
                                  AND mine.user_id = %(uid)s
            WHERE theirs.user_id = ot.user_id) AS shared_interests
    FROM my_trips mt
    JOIN Trip ot     ON ot.destination_id = mt.destination_id
                    AND ot.start_date <= mt.end_date
                    AND ot.end_date   >= mt.start_date
    JOIN "User" u    ON u.user_id = ot.user_id
    LEFT JOIN Match sent ON sent.requester_trip_id = mt.trip_id AND sent.target_trip_id = ot.trip_id
    LEFT JOIN Match inc  ON inc.requester_trip_id  = ot.trip_id AND inc.target_trip_id  = mt.trip_id
    WHERE ot.user_id <> %(uid)s
      AND ot.visibility = 'public'
      AND u.account_status <> 'suspended'
),
ranked AS (
    SELECT c.*,
           COUNT(*)     OVER (PARTITION BY c.my_trip_id) AS total_for_trip,
           ROW_NUMBER() OVER (PARTITION BY c.my_trip_id
                              ORDER BY (c.sent_status IS NULL AND c.incoming_status IS NULL) DESC,
                                       c.shared_interests DESC, c.overlap_days DESC, c.their_trip_id) AS rn
    FROM candidates c
)
SELECT r.*,
       u.first_name, u.last_name,
       u.first_name || ' ' || u.last_name AS name,
       u.profile_photo_url,
       rv.avg_rating,
       COALESCE(rv.review_count, 0) AS review_count
FROM ranked r
JOIN "User" u ON u.user_id = r.their_user_id
LEFT JOIN LATERAL (
    SELECT ROUND(AVG(rating), 1) AS avg_rating, COUNT(*) AS review_count
    FROM Review
    WHERE reviewed_user_id = r.their_user_id
) rv ON TRUE
WHERE r.rn <= %(lim)s
ORDER BY r.my_trip_id, r.rn;
"""


@buddies_bp.route("/buddies", methods=["GET"])
@login_required
def find_buddies():
    user_id = session["user_id"]

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(MY_TRIPS_SQL, {"uid": user_id})
            my_trips = cur.fetchall()
            cur.execute(BUDDIES_SQL, {"uid": user_id, "lim": PER_TRIP_LIMIT})
            rows = cur.fetchall()
    finally:
        conn.close()

    # group the travelers under each of my trips
    by_trip = {t["trip_id"]: [] for t in my_trips}
    totals = {}
    for r in rows:
        r["state"] = _get_match_state(
            r
        )  # accepted / pending / incoming / rejected / None
        by_trip[r["my_trip_id"]].append(r)
        totals[r["my_trip_id"]] = r["total_for_trip"]
    for t in my_trips:
        t["buddies"] = by_trip[t["trip_id"]]
        t["total"] = totals.get(t["trip_id"], 0)

    return render_template(
        "buddies.html", trips=my_trips, per_trip_limit=PER_TRIP_LIMIT
    )
