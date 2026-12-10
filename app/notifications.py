import psycopg
from flask import Blueprint, abort, flash, redirect, render_template, session, url_for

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
                SELECT COUNT(*) AS n
                FROM Match m
                JOIN Trip t ON t.trip_id = m.target_trip_id
                WHERE t.user_id = %s AND m.status = 'pending';
                """,
                (user_id,),
            )
            return {"pending_count": cur.fetchone()["n"]}
    except psycopg.Error:
        return {"pending_count": 0}   # a counter must never break the page
    finally:
        if conn is not None:
            conn.close()


@notifications_bp.route("/notifications", methods=["GET"])
def index():
    user_id = session.get("user_id")
    if user_id is None:
        flash("Please log in to see your notifications.", "error")
        return redirect(url_for("auth.login"))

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
    finally:
        conn.close()

    return render_template("notifications.html", requests=requests)


@notifications_bp.route("/notifications/<int:match_id>/<action>", methods=["POST"])
def respond(match_id, action):
    user_id = session.get("user_id")
    if user_id is None:
        flash("Please log in first.", "error")
        return redirect(url_for("auth.login"))

    new_status = RESPONSES.get(action)
    if new_status is None:
        abort(404)

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            # Only the owner of the target trip may answer, and only once
            # (status must still be 'pending').
            cur.execute(
                """
                UPDATE Match
                SET status = %s,
                    responded_at = CURRENT_TIMESTAMP
                WHERE match_id = %s
                  AND status = 'pending'
                  AND target_trip_id IN (SELECT trip_id FROM Trip WHERE user_id = %s);
                """,
                (new_status, match_id, user_id),
            )
            updated = cur.rowcount
        conn.commit()
    except psycopg.Error as exc:
        conn.rollback()
        flash(f"Database error: {exc.diag.message_primary}", "error")
        return redirect(url_for("notifications.index"))
    finally:
        conn.close()

    if updated == 0:
        flash("This request does not exist, is not yours, or was already answered.", "error")
    else:
        flash(f"Match request {new_status}.", "success")
    return redirect(url_for("notifications.index"))
