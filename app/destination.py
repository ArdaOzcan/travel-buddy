from datetime import date

import psycopg
from flask import (
    Blueprint,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from psycopg.rows import dict_row

from .db import get_db_connection
from .recommendations import get_recommendations_data

destination_bp = Blueprint("destination", __name__)


@destination_bp.route("/destination/<int:destination_id>", methods=["GET"])
def destination_detail(destination_id: int):
    viewer_id = session.get("user_id")

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            # 1. Destination + Country metadata
            cur.execute(
                """
                SELECT d.*, c.name AS country_name
                FROM Destination d
                JOIN Country c ON c.country_id = d.country_id
                WHERE d.destination_id = %s;
                """,
                (destination_id,),
            )
            destination = cur.fetchone()
            if destination is None:
                abort(404)

            # 2. Aggregate stats for upcoming public trips
            cur.execute(
                """
                SELECT COUNT(*)                   AS upcoming_trips,
                       COUNT(DISTINCT t.user_id)  AS travelers,
                       MIN(t.start_date)          AS next_trip_starts
                FROM Trip t
                JOIN "User" u ON u.user_id = t.user_id
                WHERE t.destination_id = %s
                  AND t.visibility = 'public'
                  AND t.end_date >= CURRENT_DATE
                  AND u.account_status <> 'suspended';
                """,
                (destination_id,),
            )
            stats = cur.fetchone()

            # 3. Top interest among upcoming travelers here
            cur.execute(
                """
                SELECT i.name, COUNT(DISTINCT t.user_id) AS traveler_count
                FROM Trip t
                JOIN "User" u        ON u.user_id = t.user_id
                JOIN UserInterest ui ON ui.user_id = t.user_id
                JOIN Interest i      ON i.interest_id = ui.interest_id
                WHERE t.destination_id = %s
                  AND t.visibility = 'public'
                  AND t.end_date >= CURRENT_DATE
                  AND u.account_status <> 'suspended'
                GROUP BY i.name
                ORDER BY traveler_count DESC, i.name ASC
                LIMIT 5;
                """,
                (destination_id,),
            )
            top_interests = cur.fetchall()

            # 4. Upcoming public trips to this destination (with overlap & shared interests if logged in)
            cur.execute(
                """
                WITH my_interests AS (
                    SELECT interest_id
                    FROM UserInterest
                    WHERE user_id = %(viewer_id)s
                )
                SELECT t.trip_id,
                       t.user_id,
                       u.first_name || ' ' || u.last_name AS traveler_name,
                       t.start_date,
                       t.end_date,
                       t.travel_style,
                       COALESCE(ov.max_overlap_days, 0) AS overlap_days,
                       COALESCE(si.shared_count, 0)     AS shared_interests,
                       si.shared_names                  AS shared_interest_names,
                       r.avg_rating,
                       COALESCE(r.review_count, 0)      AS review_count
                FROM Trip t
                JOIN "User" u ON u.user_id = t.user_id
                LEFT JOIN LATERAL (
                    SELECT MAX(
                        LEAST(t.end_date, mt.end_date)
                        - GREATEST(t.start_date, mt.start_date) + 1
                    ) AS max_overlap_days
                    FROM Trip mt
                    WHERE mt.user_id = %(viewer_id)s
                      AND mt.destination_id = t.destination_id
                      AND mt.start_date <= t.end_date
                      AND mt.end_date   >= t.start_date
                ) ov ON %(viewer_id)s IS NOT NULL
                LEFT JOIN LATERAL (
                    SELECT COUNT(*) AS shared_count,
                           STRING_AGG(i.name, ', ' ORDER BY i.name) AS shared_names
                    FROM UserInterest ui
                    JOIN my_interests mi ON mi.interest_id = ui.interest_id
                    JOIN Interest i      ON i.interest_id = ui.interest_id
                    WHERE ui.user_id = t.user_id
                ) si ON %(viewer_id)s IS NOT NULL
                LEFT JOIN (
                    SELECT reviewed_user_id,
                           ROUND(AVG(rating), 1) AS avg_rating,
                           COUNT(*)              AS review_count
                    FROM Review
                    GROUP BY reviewed_user_id
                ) r ON r.reviewed_user_id = t.user_id
                WHERE t.destination_id = %(dest_id)s
                  AND t.visibility = 'public'
                  AND t.end_date >= CURRENT_DATE
                  AND u.account_status <> 'suspended'
                ORDER BY (t.user_id = %(viewer_id)s) DESC,
                         (COALESCE(ov.max_overlap_days, 0) > 0) DESC,
                         COALESCE(si.shared_count, 0) DESC,
                         t.start_date ASC;
                """,
                {"dest_id": destination_id, "viewer_id": viewer_id},
            )
            upcoming_trips = cur.fetchall()
    finally:
        conn.close()

    return render_template(
        "destination.html",
        destination=destination,
        stats=stats,
        top_interests=top_interests,
        upcoming_trips=upcoming_trips,
        today=date.today().isoformat(),
    )
