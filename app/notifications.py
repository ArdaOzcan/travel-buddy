import psycopg
from flask import Blueprint, abort, flash, redirect, render_template, session, url_for

from .auth import login_required
from .db import get_db_connection

notifications_bp = Blueprint("notifications", __name__)

# URL action -> new Match.status value
RESPONSES = {"accept": "accepted", "reject": "rejected"}


@notifications_bp.app_context_processor
def inject_pending_count():
    """Makes `pending_count` available in every template (for the nav link)."""
    user_id = session.get("user_id")
    if user_id is None:
        return {"pending_count": 0}

    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT (
                    SELECT COUNT(*)
                    FROM Match m
                    JOIN Trip t ON t.trip_id = m.target_trip_id
                    WHERE t.user_id = %(uid)s AND m.status = 'pending'
                ) + (
                    SELECT COUNT(*)
                    FROM ActivityParticipant ap
                    JOIN Activity a ON a.activity_id = ap.activity_id
                    WHERE a.organizer_id = %(uid)s
                      AND a.status = 'active'
                      AND ap.status = 'pending'
                ) AS n;
                """,
                {"uid": user_id},
            )
            return {"pending_count": cur.fetchone()["n"]}
    except psycopg.Error:
        return {"pending_count": 0}   # a counter must never break the page
    finally:
        if conn is not None:
            conn.close()


@notifications_bp.route("/notifications", methods=["GET"])
@login_required
def index():
    user_id = session.get("user_id")

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            # Incoming match requests: someone else's trip (requester) asked to
            # match with one of MY trips (target) and I have not answered yet.
            cur.execute(
                """
                SELECT m.match_id, m.created_at,
                       ru.user_id AS requester_id,
                       ru.first_name || ' ' || ru.last_name AS requester_name,
                       d.name  AS city,
                       c.name  AS country,
                       rt.start_date AS their_start, rt.end_date AS their_end,
                       mt.start_date AS my_start,    mt.end_date AS my_end
                FROM Match m
                JOIN Trip mt       ON mt.trip_id = m.target_trip_id       -- my trip
                JOIN Trip rt       ON rt.trip_id = m.requester_trip_id    -- their trip
                JOIN "User" ru     ON ru.user_id = rt.user_id
                JOIN Destination d ON d.destination_id = mt.destination_id
                JOIN Country c     ON c.country_id = d.country_id
                WHERE mt.user_id = %s
                  AND m.status = 'pending'
                ORDER BY m.created_at DESC;
                """,
                (user_id,),
            )
            requests = cur.fetchall()

            # Incoming activity join requests for activities organized by me.
            cur.execute(
                """
                SELECT ap.activity_id,
                       ap.user_id AS requester_id,
                       ap.joined_at AS requested_at,
                       u.first_name || ' ' || u.last_name AS requester_name,
                       a.title AS activity_title,
                       a.start_time,
                       a.max_participants,
                       d.name AS city,
                       c.name AS country,
                       COALESCE(pc.joined_count, 0) AS joined_count
                FROM ActivityParticipant ap
                JOIN Activity a    ON a.activity_id = ap.activity_id
                JOIN "User" u      ON u.user_id = ap.user_id
                JOIN Destination d ON d.destination_id = a.destination_id
                JOIN Country c     ON c.country_id = d.country_id
                LEFT JOIN (
                    SELECT activity_id, COUNT(*) AS joined_count
                    FROM ActivityParticipant
                    WHERE status = 'joined'
                    GROUP BY activity_id
                ) pc ON pc.activity_id = a.activity_id
                WHERE a.organizer_id = %s
                  AND a.status = 'active'
                  AND ap.status = 'pending'
                ORDER BY ap.joined_at DESC;
                """,
                (user_id,),
            )
            activity_requests = cur.fetchall()

            # Activity join requests I sent and their current status.
            cur.execute(
                """
                SELECT ap.activity_id,
                       ap.status,
                       ap.joined_at AS updated_at,
                       a.title AS activity_title,
                       a.start_time,
                       a.status AS activity_status,
                       a.organizer_id,
                       u.first_name || ' ' || u.last_name AS organizer_name,
                       d.name AS city,
                       c.name AS country
                FROM ActivityParticipant ap
                JOIN Activity a    ON a.activity_id = ap.activity_id
                JOIN "User" u      ON u.user_id = a.organizer_id
                JOIN Destination d ON d.destination_id = a.destination_id
                JOIN Country c     ON c.country_id = d.country_id
                WHERE ap.user_id = %s
                  AND a.organizer_id <> %s
                  AND ap.status IN ('pending', 'joined', 'rejected')
                ORDER BY ap.joined_at DESC
                LIMIT 30;
                """,
                (user_id, user_id),
            )
            my_activity_requests = cur.fetchall()
    finally:
        conn.close()

    return render_template(
        "notifications.html",
        requests=requests,
        activity_requests=activity_requests,
        my_activity_requests=my_activity_requests,
    )


@notifications_bp.route("/notifications/<int:match_id>/<action>", methods=["POST"])
@login_required
def respond(match_id, action):
    user_id = session.get("user_id")

    new_status = RESPONSES.get(action)
    if new_status is None:
        abort(404)

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT m.status, t.user_id AS target_user_id
                FROM Match m
                JOIN Trip t ON t.trip_id = m.target_trip_id
                WHERE m.match_id = %s;
                """,
                (match_id,),
            )
            match_row = cur.fetchone()
            if match_row is None:
                abort(404)
            if match_row["target_user_id"] != user_id:
                abort(403)
            if match_row["status"] != "pending":
                flash("This request was already answered.", "error")
                return redirect(url_for("notifications.index"))

            cur.execute(
                """
                UPDATE Match
                SET status = %s,
                    responded_at = CURRENT_TIMESTAMP
                WHERE match_id = %s
                  AND status = 'pending';
                """,
                (new_status, match_id),
            )
        conn.commit()
    except psycopg.Error as exc:
        conn.rollback()
        flash(f"Database error: {exc.diag.message_primary}", "error")
        return redirect(url_for("notifications.index"))
    finally:
        conn.close()

    flash(f"Match request {new_status}.", "success")
    return redirect(url_for("notifications.index"))
