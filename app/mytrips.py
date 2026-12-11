from functools import wraps

import psycopg
from flask import Blueprint, flash, redirect, render_template, session, url_for

from .db import get_db_connection

mytrips_bp = Blueprint("mytrips", __name__)


def login_required(view_func):
    """Ensure the user is logged in via the app's session-based auth."""
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if session.get("user_id") is None:
            flash("Please log in to view your trips.", "error")
            return redirect(url_for("auth.login"))
        return view_func(*args, **kwargs)

    return wrapped


@mytrips_bp.route("/my-trips", methods=["GET"])
@login_required
def my_trips():
    user_id = session["user_id"]

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT t.trip_id,
                       t.destination_id,
                       t.start_date,
                       t.end_date,
                       t.budget,
                       t.travel_style,
                       t.visibility,
                       (t.end_date >= CURRENT_DATE) AS is_upcoming,
                       d.name   AS city,
                       d.region AS region,
                       c.name   AS country_name
                FROM Trip t
                JOIN Destination d ON d.destination_id = t.destination_id
                JOIN Country c     ON c.country_id = d.country_id
                WHERE t.user_id = %s
                ORDER BY t.start_date DESC, t.trip_id DESC;
                """,
                (user_id,),
            )
            trips_list = cur.fetchall()

            cur.execute(
                """
                SELECT m.match_id,
                       CASE
                           WHEN req_t.user_id = %(user_id)s THEN req_t.trip_id
                           ELSE tgt_t.trip_id
                       END AS my_trip_id,
                       CASE
                           WHEN req_t.user_id = %(user_id)s THEN 'sent'
                           ELSE 'incoming'
                       END AS direction,
                       m.status,
                       m.created_at,
                       m.responded_at,
                       other_t.trip_id    AS other_trip_id,
                       other_t.start_date AS other_start_date,
                       other_t.end_date   AS other_end_date,
                       other_u.user_id    AS other_user_id,
                       other_u.first_name || ' ' || other_u.last_name AS other_traveler_name
                FROM Match m
                JOIN Trip req_t     ON req_t.trip_id = m.requester_trip_id
                JOIN Trip tgt_t     ON tgt_t.trip_id = m.target_trip_id
                JOIN Trip other_t   ON other_t.trip_id = CASE
                                                             WHEN req_t.user_id = %(user_id)s THEN tgt_t.trip_id
                                                             ELSE req_t.trip_id
                                                         END
                JOIN "User" other_u ON other_u.user_id = other_t.user_id
                WHERE req_t.user_id = %(user_id)s
                   OR tgt_t.user_id = %(user_id)s
                ORDER BY
                    CASE m.status
                        WHEN 'accepted' THEN 1
                        WHEN 'pending'  THEN 2
                        WHEN 'rejected' THEN 3
                        ELSE 4
                    END,
                    m.created_at DESC;
                """,
                {"user_id": user_id},
            )
            match_rows = cur.fetchall()
    except psycopg.Error as exc:
        flash(f"Database error: {exc.diag.message_primary or exc}", "error")
        return redirect(url_for("trips.index"))
    finally:
        conn.close()

    matches_by_trip = {}
    for row in match_rows:
        matches_by_trip.setdefault(row["my_trip_id"], []).append(row)

    for trip in trips_list:
        trip["matches"] = matches_by_trip.get(trip["trip_id"], [])

    return render_template("mytrips.html", trips=trips_list)


@mytrips_bp.route("/my-trips/<int:trip_id>/delete", methods=["POST"])
@login_required
def delete_my_trip(trip_id: int):
    user_id = session["user_id"]

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM Trip WHERE trip_id = %s AND user_id = %s;",
                (trip_id, user_id),
            )
            deleted = cur.rowcount
        conn.commit()
    except psycopg.Error as exc:
        conn.rollback()
        flash(f"Database error: {exc.diag.message_primary or exc}", "error")
        return redirect(url_for("mytrips.my_trips"))
    finally:
        conn.close()

    if deleted:
        flash("Trip deleted.", "success")
    else:
        flash("Trip not found or you don't have permission to delete it.", "error")

    return redirect(url_for("mytrips.my_trips"))
