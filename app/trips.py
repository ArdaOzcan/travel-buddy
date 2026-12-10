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

trips_bp = Blueprint("trips", __name__)


def format_date(d):
    return d.strftime("%d.%m.%Y") if d else ""


def match_state(r):
    """Collapse both directions of a pair into one state for the UI."""
    sent, incoming = r["sent_status"], r["incoming_status"]
    if "accepted" in (sent, incoming):
        return "accepted"
    if sent == "pending":
        return "pending"  # I asked, waiting on them
    if incoming == "pending":
        return "incoming"  # they asked me; clicking Match accepts
    if sent == "rejected":
        return "rejected"
    return None  # nothing yet, show the Match button


@trips_bp.route("/trips/<int:trip_id>", methods=["GET"])
def trips(trip_id: int):
    if "user_id" not in session:
        return redirect(url_for("auth.login"))

    viewer_id = session["user_id"]

    conn = get_db_connection()
    try:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                "SELECT * FROM Trip WHERE visibility = 'public' AND trip_id = %s;",
                (trip_id,),
            )
            trip = cur.fetchone()
            if trip is None:
                abort(404)

            cur.execute(
                "SELECT * FROM Destination WHERE destination_id = %s;",
                (trip["destination_id"],),
            )
            destination = cur.fetchone()
            if destination is None:
                abort(404)

            cur.execute(
                'SELECT first_name, last_name FROM "User" WHERE user_id = %s;',
                (trip["user_id"],),
            )
            names = cur.fetchone()
            if names is None:
                abort(404)

            organizer_name = f"{names['first_name']} {names['last_name']}"
            organizer_id = trip["user_id"]
            is_own_trip = (viewer_id == organizer_id)

            overlaps = []
            if not is_own_trip:
                cur.execute(
                    """
                    SELECT t.trip_id,
                           t.start_date,
                           t.end_date,
                           GREATEST(t.start_date, %(start)s) AS overlap_start,
                           LEAST(t.end_date, %(end)s)        AS overlap_end,
                           (LEAST(t.end_date, %(end)s)
                              - GREATEST(t.start_date, %(start)s) + 1) AS overlap_days,
                           sent.status AS sent_status,
                           inc.status  AS incoming_status
                    FROM Trip AS t
                    LEFT JOIN Match AS sent
                           ON sent.requester_trip_id = t.trip_id
                          AND sent.target_trip_id    = %(target)s
                    LEFT JOIN Match AS inc
                           ON inc.requester_trip_id  = %(target)s
                          AND inc.target_trip_id     = t.trip_id
                    WHERE t.user_id = %(viewer)s
                      AND t.destination_id = %(dest)s
                      AND t.start_date <= %(end)s
                      AND t.end_date   >= %(start)s
                    ORDER BY overlap_start;
                    """,
                    {
                        "start": trip["start_date"],
                        "end": trip["end_date"],
                        "target": trip_id,
                        "viewer": viewer_id,
                        "dest": trip["destination_id"],
                    },
                )
                for r in cur.fetchall():
                    overlaps.append(
                        {
                            "trip_id": r["trip_id"],
                            "start_date": format_date(r["start_date"]),
                            "end_date": format_date(r["end_date"]),
                            "overlap_start": format_date(r["overlap_start"]),
                            "overlap_end": format_date(r["overlap_end"]),
                            "overlap_days": r["overlap_days"],
                            "state": match_state(r),
                        }
                    )
    except psycopg.Error:
        abort(500)
    finally:
        conn.close()

    destination_name = (
        f"{destination['name']}, {destination['region']}"
        if destination["region"] is not None
        else destination["name"]
    )

    return render_template(
        "trip.html",
        trip_id=trip_id,
        destination_name=destination_name,
        start_date=format_date(trip["start_date"]),
        end_date=format_date(trip["end_date"]),
        travel_style=(trip.get("travel_style") or "").capitalize(),
        organizer_id=organizer_id,
        organizer_name=organizer_name,
        is_own_trip=is_own_trip,
        overlaps=overlaps,
    )


@trips_bp.route("/trips/<int:trip_id>/match", methods=["POST"])
def match_trip(trip_id: int):
    if "user_id" not in session:
        return redirect(url_for("auth.login"))

    viewer_id = session["user_id"]
    my_trip_id = request.form.get("my_trip_id", type=int)
    if my_trip_id is None:
        abort(400)

    accepted = False
    conn = get_db_connection()
    try:
        with conn.cursor(row_factory=dict_row) as cur:
            # Re-validate server-side: never trust the form.
            cur.execute(
                """
                SELECT 1
                FROM Trip AS target
                JOIN Trip AS mine
                  ON mine.destination_id = target.destination_id
                 AND mine.start_date <= target.end_date
                 AND mine.end_date   >= target.start_date
                WHERE target.trip_id = %s
                  AND target.visibility = 'public'
                  AND target.user_id <> %s
                  AND mine.trip_id = %s
                  AND mine.user_id = %s;
                """,
                (trip_id, viewer_id, my_trip_id, viewer_id),
            )
            if cur.fetchone() is None:
                abort(403)

            # If they already requested this trip of mine, accept instead of
            # creating a second row in the opposite direction.
            cur.execute(
                """
                UPDATE Match
                SET status = 'accepted', responded_at = CURRENT_TIMESTAMP
                WHERE requester_trip_id = %s
                  AND target_trip_id    = %s
                  AND status = 'pending';
                """,
                (trip_id, my_trip_id),
            )
            accepted = cur.rowcount > 0

            if not accepted:
                cur.execute(
                    """
                    INSERT INTO Match (requester_trip_id, target_trip_id)
                    VALUES (%s, %s)
                    ON CONFLICT (requester_trip_id, target_trip_id) DO NOTHING;
                    """,
                    (my_trip_id, trip_id),
                )
        conn.commit()
    except psycopg.Error:
        conn.rollback()
        abort(500)
    finally:
        conn.close()

    flash("It's a match!" if accepted else "Match request sent!")
    return redirect(url_for("trips.trips", trip_id=trip_id))


@trips_bp.route("/", methods=["GET"])
def index():
    city_filter = request.args.get("city", "").strip()
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            # Destinations for dropdown
            cur.execute("""
                SELECT d.destination_id, d.name AS name, c.name AS country_name
                FROM Destination d
                JOIN Country c ON d.country_id = c.country_id
                ORDER BY c.name, d.name;
            """)
            destinations = cur.fetchall()

            # Public trips with optional city filter
            if city_filter:
                cur.execute(
                    """
                    SELECT t.trip_id, u.first_name || ' ' || u.last_name AS traveler_name,
                           t.start_date, t.end_date,
                           t.travel_style, d.name, c.name AS country_name
                    FROM Trip t
                    JOIN "User" u ON t.user_id = u.user_id
                    JOIN Destination d ON t.destination_id = d.destination_id
                    JOIN Country c ON d.country_id = c.country_id
                    WHERE t.visibility = 'public' AND d.name ILIKE %s
                    ORDER BY t.start_date ASC
                    LIMIT 20;
                """,
                    (f"%{city_filter}%",),
                )
            else:
                cur.execute("""
                    SELECT t.trip_id, u.first_name || ' ' || u.last_name AS traveler_name,
                           t.start_date, t.end_date,
                           t.travel_style, d.name, c.name AS country_name
                    FROM Trip t
                    JOIN "User" u ON t.user_id = u.user_id
                    JOIN Destination d ON t.destination_id = d.destination_id
                    JOIN Country c ON d.country_id = c.country_id
                    WHERE t.visibility = 'public'
                    ORDER BY t.start_date ASC
                    LIMIT 20;
                """)
            trips = cur.fetchall()
    finally:
        conn.close()

    return render_template(
        "index.html",
        destinations=destinations,
        trips=trips,
        city_filter=city_filter,
    )


@trips_bp.route("/trips", methods=["POST"])
def create_trip():
    traveler_email = request.form.get("traveler_email", "").strip().lower()
    destination_id = request.form.get("destination_id", "").strip()
    start_date = request.form.get("start_date", "").strip()
    end_date = request.form.get("end_date", "").strip()
    travel_style = request.form.get("travel_style", "budget").strip()

    if not all([traveler_email, destination_id, start_date, end_date]):
        flash("All fields are required.", "error")
        return redirect(url_for("trips.index"))

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                'SELECT user_id FROM "User" WHERE email = %s;', (traveler_email,)
            )
            user = cur.fetchone()
            if user is None:
                flash("No user with this e-mail.", "error")
                return redirect(url_for("trips.index"))
            cur.execute(
                """
                INSERT INTO Trip (user_id, destination_id, start_date, end_date, travel_style)
                VALUES (%s, %s, %s, %s, %s);
            """,
                (user["user_id"], destination_id, start_date, end_date, travel_style),
            )
        conn.commit()
        flash("Trip added!", "success")
    except psycopg.Error as exc:
        conn.rollback()
        flash(f"Database error: {exc.pgerror or exc}", "error")
    finally:
        conn.close()

    return redirect(url_for("trips.index"))


@trips_bp.route("/trips/<int:trip_id>/delete", methods=["POST"])
def delete_trip(trip_id):
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM Trip WHERE trip_id = %s;", (trip_id,))
        conn.commit()
        flash("Trip deleted.", "success")
    finally:
        conn.close()

    return redirect(url_for("trips.index"))
