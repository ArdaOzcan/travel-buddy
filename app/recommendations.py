# Recommendations page   Owner: Özgür Özcan
# Related requirements: FR-03 (browse destinations and public trips), FR-04 (see travelers going
# to the same destination on overlapping dates, ordered by shared interests), FR-02 (interests),
# NFR-05 (only public trips of other users are shown).
#
# The page has three parts:
#   1. Popular destinations         - everyone, also guests (based on Q-04)
#   2. Travel buddies for your trips - logged-in users (same destination, overlapping dates,
#                                      ranked by shared interests)
#   3. Destinations for your interests - logged-in users (where travelers who share your
#                                      interests are going)

from datetime import date

from flask import Blueprint, flash, render_template, request, session

from .db import get_db_connection

recommendations_bp = Blueprint("recommendations", __name__)


# ---------------------------------------------------------------------------
# Filters (recommendations page). Every query gets the same optional filters as
# parameters; a filter that is NULL is ignored ("%(x)s IS NULL OR ..."), so the
# SQL text never changes and all values are passed as parameters:
#   country_id   - destination country
#   date_from    - trip starts on or after this date
#   date_to      - trip starts on or before this date
#   interest_id  - the traveler has this interest
#   travel_style - the trip's travel style
#   sort         - 'best' (default ranking), 'az' or 'za' (by name). Sorting only
#                  reorders the rows that were selected by the default ranking.
# ---------------------------------------------------------------------------

POPULAR_DESTINATIONS_SQL = """
WITH upcoming AS (
    SELECT t.trip_id, t.user_id, t.destination_id, t.start_date, t.end_date
    FROM Trip t
    JOIN Destination fd ON fd.destination_id = t.destination_id
    WHERE t.start_date > CURRENT_DATE
      AND (%(country_id)s::int    IS NULL OR fd.country_id   = %(country_id)s::int)
      AND (%(date_from)s::date    IS NULL OR t.start_date   >= %(date_from)s::date)
      AND (%(date_to)s::date      IS NULL OR t.start_date   <= %(date_to)s::date)
      AND (%(travel_style)s::text IS NULL OR t.travel_style  = %(travel_style)s::text)
      AND (%(interest_id)s::int   IS NULL OR EXISTS (
              SELECT 1 FROM UserInterest fi
              WHERE fi.user_id = t.user_id AND fi.interest_id = %(interest_id)s::int))
),
destination_stats AS (
    SELECT up.destination_id,
           COUNT(*)                   AS upcoming_trips,
           COUNT(DISTINCT up.user_id) AS travelers,
           MIN(up.start_date)         AS next_trip_starts
    FROM upcoming up
    GROUP BY up.destination_id
    HAVING COUNT(DISTINCT up.user_id) >= 2
),
top_interest AS (
    SELECT up.destination_id,
           i.name AS interest_name,
           ROW_NUMBER() OVER (
               PARTITION BY up.destination_id
               ORDER BY COUNT(DISTINCT up.user_id) DESC, i.name
           ) AS interest_rank
    FROM upcoming up
    JOIN UserInterest ui ON ui.user_id = up.user_id
    JOIN Interest i      ON i.interest_id = ui.interest_id
    WHERE up.destination_id IN (SELECT destination_id FROM destination_stats)
    GROUP BY up.destination_id, i.name
)
SELECT * FROM (
    SELECT d.destination_id,
           d.name  AS city,
           c.name  AS country,
           s.upcoming_trips,
           s.travelers,
           s.next_trip_starts,
           ti.interest_name AS top_interest
    FROM destination_stats s
    JOIN Destination d       ON d.destination_id = s.destination_id
    JOIN Country c           ON c.country_id     = d.country_id
    LEFT JOIN top_interest ti ON ti.destination_id = s.destination_id
                             AND ti.interest_rank  = 1
    ORDER BY s.upcoming_trips DESC, s.travelers DESC, s.next_trip_starts, d.name
    LIMIT 10
) ranked
ORDER BY CASE WHEN %(sort)s = 'az' THEN city END ASC,
         CASE WHEN %(sort)s = 'za' THEN city END DESC,
         upcoming_trips DESC, travelers DESC, next_trip_starts, city;
"""

# Other travelers' public, upcoming trips that overlap with one of my upcoming trips at the
# same destination. Pairs that already have a match request (in either direction) and
# suspended accounts are skipped. Ranked by shared interests, then by overlapping days.
TRAVEL_BUDDIES_SQL = """
WITH my_trips AS (
    SELECT t.trip_id, t.destination_id, t.start_date, t.end_date
    FROM Trip t
    WHERE t.user_id = %(user_id)s
      AND t.end_date >= CURRENT_DATE
),
my_interests AS (
    SELECT ui.interest_id
    FROM UserInterest ui
    WHERE ui.user_id = %(user_id)s
),
candidates AS (
    SELECT mt.trip_id          AS my_trip_id,
           ot.trip_id          AS their_trip_id,
           ot.user_id          AS their_user_id,
           ot.destination_id,
           ot.start_date,
           ot.end_date,
           ot.travel_style,
           ot.budget,
           LEAST(mt.end_date, ot.end_date) - GREATEST(mt.start_date, ot.start_date) + 1
                               AS overlap_days
    FROM my_trips mt
    JOIN Trip ot ON ot.destination_id = mt.destination_id
                AND ot.start_date    <= mt.end_date
                AND ot.end_date      >= mt.start_date
    JOIN "User" u ON u.user_id = ot.user_id
    JOIN Destination od ON od.destination_id = ot.destination_id
    WHERE ot.user_id <> %(user_id)s
      AND (%(country_id)s::int    IS NULL OR od.country_id   = %(country_id)s::int)
      AND (%(date_from)s::date    IS NULL OR ot.start_date  >= %(date_from)s::date)
      AND (%(date_to)s::date      IS NULL OR ot.start_date  <= %(date_to)s::date)
      AND (%(travel_style)s::text IS NULL OR ot.travel_style = %(travel_style)s::text)
      AND (%(interest_id)s::int   IS NULL OR EXISTS (
              SELECT 1 FROM UserInterest fi
              WHERE fi.user_id = ot.user_id AND fi.interest_id = %(interest_id)s::int))
      AND ot.end_date >= CURRENT_DATE              -- their trip is not over yet
      AND ot.visibility = 'public'
      AND u.account_status <> 'suspended'
      AND NOT EXISTS (
          SELECT 1
          FROM Match m
          WHERE (m.requester_trip_id = mt.trip_id AND m.target_trip_id = ot.trip_id)
             OR (m.requester_trip_id = ot.trip_id AND m.target_trip_id = mt.trip_id)
      )
),
scored AS (
    SELECT c.*,
           COUNT(mi.interest_id) AS shared_interests,
           STRING_AGG(i.name, ', ' ORDER BY i.name) AS shared_interest_names
    FROM candidates c
    LEFT JOIN UserInterest ui ON ui.user_id = c.their_user_id
    LEFT JOIN my_interests mi ON mi.interest_id = ui.interest_id
    LEFT JOIN Interest i      ON i.interest_id = mi.interest_id
    GROUP BY c.my_trip_id, c.their_trip_id, c.their_user_id, c.destination_id,
             c.start_date, c.end_date, c.travel_style, c.budget, c.overlap_days
)
SELECT * FROM (
SELECT s.their_trip_id,
       s.their_user_id,
       u.first_name || ' ' || u.last_name AS traveler_name,
       d.name   AS city,
       co.name  AS country,
       s.start_date,
       s.end_date,
       s.travel_style,
       s.budget,
       s.overlap_days,
       s.shared_interests,
       s.shared_interest_names,
       mt.start_date AS my_start_date,
       mt.end_date   AS my_end_date,
       r.avg_rating,
       COALESCE(r.review_count, 0) AS review_count
FROM scored s
JOIN "User" u       ON u.user_id        = s.their_user_id
JOIN Destination d  ON d.destination_id = s.destination_id
JOIN Country co     ON co.country_id    = d.country_id
JOIN Trip mt        ON mt.trip_id       = s.my_trip_id
LEFT JOIN (
    SELECT reviewed_user_id, ROUND(AVG(rating), 1) AS avg_rating, COUNT(*) AS review_count
    FROM Review
    GROUP BY reviewed_user_id
) r ON r.reviewed_user_id = s.their_user_id
ORDER BY s.shared_interests DESC, s.overlap_days DESC, s.start_date
LIMIT 20
) ranked
ORDER BY CASE WHEN %(sort)s = 'az' THEN traveler_name END ASC,
         CASE WHEN %(sort)s = 'za' THEN traveler_name END DESC,
         shared_interests DESC, overlap_days DESC, start_date;
"""

# Destinations where travelers who share at least one of my interests are going,
# excluding destinations I already have an upcoming trip to and suspended accounts.
INTEREST_DESTINATIONS_SQL = """
WITH similar_travelers AS (
    SELECT ui.user_id,
           COUNT(*) AS shared_interests
    FROM UserInterest ui
    WHERE ui.interest_id IN (SELECT interest_id FROM UserInterest WHERE user_id = %(user_id)s)
      AND ui.user_id <> %(user_id)s
    GROUP BY ui.user_id
)
SELECT * FROM (
SELECT d.destination_id,
       d.name AS city,
       c.name AS country,
       COUNT(DISTINCT t.user_id)  AS similar_travelers,
       MAX(st.shared_interests)   AS max_shared_interests,
       MIN(t.start_date)          AS next_trip_starts
FROM similar_travelers st
JOIN "User" u      ON u.user_id = st.user_id
JOIN Trip t        ON t.user_id = st.user_id
JOIN Destination d ON d.destination_id = t.destination_id
JOIN Country c     ON c.country_id = d.country_id
WHERE t.start_date > CURRENT_DATE
  AND t.visibility = 'public'
  AND u.account_status <> 'suspended'
  AND (%(country_id)s::int    IS NULL OR c.country_id   = %(country_id)s::int)
  AND (%(date_from)s::date    IS NULL OR t.start_date  >= %(date_from)s::date)
  AND (%(date_to)s::date      IS NULL OR t.start_date  <= %(date_to)s::date)
  AND (%(travel_style)s::text IS NULL OR t.travel_style = %(travel_style)s::text)
  AND (%(interest_id)s::int   IS NULL OR EXISTS (
          SELECT 1 FROM UserInterest fi
          WHERE fi.user_id = st.user_id AND fi.interest_id = %(interest_id)s::int))
  AND NOT EXISTS (
      SELECT 1
      FROM Trip mine
      WHERE mine.user_id = %(user_id)s
        AND mine.destination_id = t.destination_id
        AND mine.end_date >= CURRENT_DATE
  )
GROUP BY d.destination_id, d.name, c.name
ORDER BY similar_travelers DESC, max_shared_interests DESC, next_trip_starts, d.name
LIMIT 10
) ranked
ORDER BY CASE WHEN %(sort)s = 'az' THEN city END ASC,
         CASE WHEN %(sort)s = 'za' THEN city END DESC,
         similar_travelers DESC, max_shared_interests DESC, next_trip_starts, city;
"""


NO_FILTERS = {
    "country_id": None,
    "date_from": None,
    "date_to": None,
    "interest_id": None,
    "travel_style": None,
    "sort": "best",
}


def get_recommendations_data(
    cur,
    user_id,
    popular_limit=10,
    buddies_limit=20,
    interest_dest_limit=10,
    filters=None,
):
    f = {**NO_FILTERS, **(filters or {})}

    popular_sql = POPULAR_DESTINATIONS_SQL.replace("LIMIT 10\n", "LIMIT %(lim)s\n")
    cur.execute(popular_sql, {**f, "user_id": user_id, "lim": popular_limit})
    popular = cur.fetchall()

    buddies = []
    interest_destinations = []
    has_interests = False
    has_upcoming_trip = False

    if user_id is not None:
        cur.execute(
            """
            SELECT
                EXISTS (SELECT 1 FROM UserInterest WHERE user_id = %(user_id)s) AS has_interests,
                EXISTS (
                    SELECT 1 FROM Trip
                    WHERE user_id = %(user_id)s AND end_date >= CURRENT_DATE
                ) AS has_upcoming_trip;
            """,
            {"user_id": user_id},
        )
        flags = cur.fetchone()
        has_interests = flags["has_interests"]
        has_upcoming_trip = flags["has_upcoming_trip"]

        if has_upcoming_trip:
            buddies_sql = TRAVEL_BUDDIES_SQL.replace(
                "LIMIT 20\n", "LIMIT %(buddies_lim)s\n"
            )
            cur.execute(
                buddies_sql, {**f, "user_id": user_id, "buddies_lim": buddies_limit}
            )
            buddies = cur.fetchall()

        if has_interests:
            dest_sql = INTEREST_DESTINATIONS_SQL.replace(
                "LIMIT 10\n", "LIMIT %(dest_lim)s\n"
            )
            cur.execute(
                dest_sql, {**f, "user_id": user_id, "dest_lim": interest_dest_limit}
            )
            interest_destinations = cur.fetchall()

    return {
        "popular": popular,
        "buddies": buddies,
        "interest_destinations": interest_destinations,
        "has_interests": has_interests,
        "has_upcoming_trip": has_upcoming_trip,
    }


TRAVEL_STYLES = ("budget", "backpacking", "comfort", "luxury", "adventure")
SORTS = {"best": "Best match", "az": "Name A–Z", "za": "Name Z–A"}


def _int_or_none(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _date_or_none(value):
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None


def read_filters(args):
    """Read the filter bar from the query string. Invalid values are ignored."""
    filters = {
        "country_id": _int_or_none(args.get("country")),
        "date_from": _date_or_none(args.get("from")),
        "date_to": _date_or_none(args.get("to")),
        "interest_id": _int_or_none(args.get("interest")),
        "travel_style": (
            args.get("style") if args.get("style") in TRAVEL_STYLES else None
        ),
        "sort": args.get("sort") if args.get("sort") in SORTS else "best",
    }
    if (
        filters["date_from"]
        and filters["date_to"]
        and filters["date_from"] > filters["date_to"]
    ):
        flash(
            "The 'from' date is after the 'to' date, so the date filter was not applied.",
            "error",
        )
        filters["date_from"] = filters["date_to"] = None
    return filters


@recommendations_bp.route("/recommendations", methods=["GET"])
def recommendations():
    user_id = session.get("user_id")
    filters = read_filters(request.args)
    active = sum(
        1
        for k, v in filters.items()
        if v is not None and not (k == "sort" and v == "best")
    )

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            data = get_recommendations_data(cur, user_id, filters=filters)
            # options for the filter bar
            cur.execute(
                "SELECT c.country_id, c.name FROM Country c "
                "WHERE EXISTS (SELECT 1 FROM Destination d WHERE d.country_id = c.country_id) "
                "ORDER BY c.name"
            )
            countries = cur.fetchall()
            cur.execute("SELECT interest_id, name FROM Interest ORDER BY name")
            interests = cur.fetchall()
    finally:
        conn.close()

    return render_template(
        "recommendations.html",
        filters=filters,
        active_filters=active,
        countries=countries,
        interests=interests,
        travel_styles=TRAVEL_STYLES,
        sorts=SORTS,
        today=date.today(),
        **data,
    )
