from datetime import date
from decimal import Decimal, InvalidOperation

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

from .auth import login_required
from .db import get_db_connection
from .group_chat import get_group_members, is_group_chat_open
from .recommendations import get_recommendations_data

trips_bp = Blueprint("trips", __name__)

# Same values as the CHECK constraints in sql/*_trip.sql
TRAVEL_STYLES = ("budget", "backpacking", "comfort", "luxury", "adventure")
VISIBILITIES = ("public", "private")


@trips_bp.route("/", methods=["GET"])
def index():
    return show_home()


def show_home(form=None, status=200):
    """Home page. After an error in the trip form it is shown again with what the user typed."""
    user_id = session.get("user_id")
    form = form or {}

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            recs = get_recommendations_data(
                cur, user_id, popular_limit=6, buddies_limit=4, interest_dest_limit=4
            )
            cur.execute(
                "SELECT c.country_id, c.name FROM Country c "
                "WHERE EXISTS (SELECT 1 FROM Destination d WHERE d.country_id = c.country_id) "
                "ORDER BY c.name"
            )

            countries = cur.fetchall()

            # home page map: top 100 cities by upcoming public trips
            cur.execute(
                """
                SELECT d.destination_id,
                       d.name AS city,
                       c.name AS country,
                       d.latitude::float AS lat,
                       d.longitude::float AS lng,
                       COUNT(*) AS trips
                FROM Trip t
                JOIN Destination d ON d.destination_id = t.destination_id
                JOIN Country c     ON c.country_id = d.country_id
                JOIN "User" u      ON u.user_id = t.user_id
                WHERE t.start_date > CURRENT_DATE
                  AND t.visibility = 'public'
                  AND u.account_status <> 'suspended'
                GROUP BY d.destination_id, d.name, c.name
                ORDER BY trips DESC
                LIMIT 100;
                """
            )
            explore = cur.fetchall()

            # the form sends only the city, its country is needed to select both again
            form_country_id = None
            if form.get("destination_id"):
                cur.execute(
                    "SELECT country_id FROM Destination WHERE destination_id = %s;",
                    (form["destination_id"],),
                )
                row = cur.fetchone()
                form_country_id = row["country_id"] if row else None
    finally:
        conn.close()

    for e in explore:
        e["url"] = url_for("destination.destination_detail", destination_id=e["destination_id"])

    # today: lower bound for the trip date pickers and "departs in" on the boards
    page = render_template(
        "index.html",
        countries=countries,
        today=date.today(),
        explore=explore,
        form=form,
        form_country_id=form_country_id,
        travel_styles=TRAVEL_STYLES,
        **recs,
    )
    return page, status


def _format_date(d):
    return d.strftime("%d.%m.%Y") if d else ""


def _get_match_state(r):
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


def _back(default_url):
    """After a match button: go back to the page the button was on (form field "next"),
    but only to a page of this site, otherwise to default_url."""
    next_url = request.form.get("next", "")
    
    if next_url.startswith("/") and not next_url.startswith("//"):
        return redirect(next_url)
    return redirect(default_url)


@trips_bp.route("/trips/<int:trip_id>", methods=["GET"])
def get_trip(trip_id: int):
    user_id = session.get("user_id")

    conn = get_db_connection()
    try:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT  trip_id, d.destination_id, d.name AS destination_name, c.name AS country_name, start_date, end_date, t.travel_style, t.visibility,
                        d.latitude::float AS lat, d.longitude::float AS lng,
                        u.user_id AS organizer_id, CONCAT(u.first_name, ' ', u.last_name) AS organizer_name,
                        (t.user_id = %(user_id)s) AS is_own_trip
                FROM Trip t, Destination d, "User" u, Country c
                WHERE   t.trip_id = %(trip_id)s AND t.user_id = u.user_id
                        AND (t.visibility = 'public' OR t.user_id = %(user_id)s)  -- private: only the owner
                        AND d.destination_id = t.destination_id
                        AND c.country_id = d.country_id;  
                """,
                {"trip_id": trip_id, "user_id": user_id},
            )
            trip_data = cur.fetchone()
            if trip_data is None:
                abort(404)

            overlaps = []
            if user_id is not None and not trip_data["is_own_trip"]:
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
                        "start": trip_data["start_date"],
                        "end": trip_data["end_date"],
                        "target": trip_id,
                        "viewer": user_id,
                        "dest": trip_data["destination_id"],
                    },
                )
                for r in cur.fetchall():
                    overlaps.append(
                        {
                            "trip_id": r["trip_id"],
                            "start_date": _format_date(r["start_date"]),
                            "end_date": _format_date(r["end_date"]),
                            "overlap_start": _format_date(r["overlap_start"]),
                            "overlap_end": _format_date(r["overlap_end"]),
                            "overlap_days": r["overlap_days"],
                            "state": _get_match_state(r),
                        }
                    )

            # Group chat button: shown to members when the group chat is open.
            group_size = 0
            if user_id is not None:
                members = get_group_members(cur, trip_id)
                is_member = any(m["user_id"] == user_id for m in members)
                if is_member and is_group_chat_open(cur, trip_id, members):
                    group_size = len(members)

    except psycopg.Error:
        abort(500)
    finally:
        conn.close()

    trip_data["start_date"] = _format_date(trip_data["start_date"])
    trip_data["end_date"] = _format_date(trip_data["end_date"])

    return render_template(
        "trip.html", overlaps=overlaps, group_size=group_size, **trip_data
    )


@trips_bp.route("/trips/<int:trip_id>/match/cancel", methods=["POST"])
@login_required
def cancel_match_request(trip_id: int):
    viewer_id = session["user_id"]

    my_trip_id = request.form.get("my_trip_id", type=int)
    if my_trip_id is None:
        abort(400)

    deleted = False
    conn = get_db_connection()
    try:
        with conn.cursor(row_factory=dict_row) as cur:
            # Verify the caller owns my_trip_id and isn't targeting their own trip.
            cur.execute(
                """
                SELECT 1
                FROM Trip AS mine
                JOIN Trip AS target ON target.trip_id = %s
                WHERE mine.trip_id = %s
                  AND mine.user_id = %s
                  AND target.user_id <> %s;
                """,
                (trip_id, my_trip_id, viewer_id, viewer_id),
            )
            if cur.fetchone() is None:
                abort(403)

            cur.execute(
                """
                DELETE FROM Match
                WHERE requester_trip_id = %(my_trip_id)s
                  AND target_trip_id = %(target_trip_id)s
                  AND status = 'pending';
                """,
                {"my_trip_id": my_trip_id, "target_trip_id": trip_id},
            )
            deleted = cur.rowcount > 0
        conn.commit()
    except psycopg.Error:
        conn.rollback()
        abort(500)
    finally:
        conn.close()

    if deleted:
        flash("Cancelled match request.", "success")
    else:
        flash("No pending match request to cancel.", "error")
    return _back(url_for("trips.get_trip", trip_id=trip_id))


@trips_bp.route("/trips/<int:trip_id>/match", methods=["POST"])
@login_required
def match_trip(trip_id: int):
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
    return _back(url_for("trips.get_trip", trip_id=trip_id))


@trips_bp.route("/matches/<int:match_id>/unmatch", methods=["POST"])
@login_required
def unmatch(match_id):
    user_id = session["user_id"]

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            # Only one of the two travelers of an accepted match can remove it.
            # The chat messages of the match are removed with it (Message: ON DELETE CASCADE).
            cur.execute(
                """
                DELETE FROM Match m
                USING Trip t1, Trip t2
                WHERE m.match_id = %(match_id)s
                  AND m.status = 'accepted'
                  AND t1.trip_id = m.requester_trip_id
                  AND t2.trip_id = m.target_trip_id
                  AND %(user_id)s IN (t1.user_id, t2.user_id);
                """,
                {"match_id": match_id, "user_id": user_id},
            )
            deleted = cur.rowcount > 0
        conn.commit()
    except psycopg.Error as exc:
        conn.rollback()
        flash(f"Database error: {exc.diag.message_primary or exc}", "error")
        return _back(url_for("trips.my_trips"))
    finally:
        conn.close()

    if deleted:
        flash(
            "You are no longer matched. Your private chat with this traveler was deleted.",
            "success",
        )
    else:
        flash("Only your own accepted matches can be removed.", "error")
    return _back(url_for("trips.my_trips"))


@trips_bp.route("/countries/<int:country_id>/cities", methods=["GET"])
def country_cities(country_id):
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            # trips = how many trips go there, so the form can list popular cities first
            cur.execute(
                """
                SELECT d.destination_id, d.name, COUNT(t.trip_id) AS trips
                FROM Destination d
                LEFT JOIN Trip t ON t.destination_id = d.destination_id
                WHERE d.country_id = %s
                GROUP BY d.destination_id, d.name
                ORDER BY d.name;
                """,
                (country_id,),
            )
            rows = cur.fetchall()
    finally:
        conn.close()
    return jsonify(
        [
            {"id": r["destination_id"], "name": r["name"], "trips": r["trips"]}
            for r in rows
        ]
    )


def find_overlapping_trip(cur, user_id, start_dt, end_dt, exclude_trip_id=None):
    """Returns one of the user's trips whose dates overlap these dates, or None.
    Back-to-back trips are allowed: a trip may start on the day another one ends (travel day).
    """
    cur.execute(
        """
        SELECT t.trip_id, t.start_date, t.end_date, d.name AS city
        FROM Trip t
        JOIN Destination d ON d.destination_id = t.destination_id
        WHERE t.user_id = %(user_id)s
          AND t.start_date < %(end)s
          AND t.end_date   > %(start)s
          AND (%(exclude)s::int IS NULL OR t.trip_id <> %(exclude)s::int)
        ORDER BY t.start_date
        LIMIT 1;
        """,
        {
            "user_id": user_id,
            "start": start_dt,
            "end": end_dt,
            "exclude": exclude_trip_id,
        },
    )
    return cur.fetchone()


def read_budget(text):
    """The budget is optional: returns (budget or None, error or None)."""
    if not text:
        return None, None
    try:
        budget = Decimal(text)
        if budget < 0 or budget >= 100000000:
            return None, "Budget must be between 0 and 99,999,999."
    except InvalidOperation:
        return None, "Budget must be a number."
    return budget, None


@trips_bp.route("/trips", methods=["POST"])
@login_required
def create_trip():
    user_id = session["user_id"]
    f = request.form
    form = {
        "destination_id": f.get("destination_id", type=int),
        "start_date": f.get("start_date", "").strip(),
        "end_date": f.get("end_date", "").strip(),
        "budget": f.get("budget", "").strip(),
        "travel_style": f.get("travel_style", "budget").strip(),
        "visibility": f.get("visibility", "public"),
    }
    errors = []

    start_dt = end_dt = None
    if not all([form["destination_id"], form["start_date"], form["end_date"]]):
        errors.append("Destination, start date, and end date are required.")
    else:
        try:
            start_dt = date.fromisoformat(form["start_date"])
            end_dt = date.fromisoformat(form["end_date"])
        except ValueError:
            errors.append("Please enter valid start and end dates.")
        else:
            if end_dt < start_dt:
                errors.append("End date cannot be earlier than start date.")
            # the browser checks this too, but it can be turned off there
            if start_dt < date.today():
                errors.append("Start date can't be in the past.")

    budget, budget_error = read_budget(form["budget"])
    if budget_error:
        errors.append(budget_error)
    if form["travel_style"] not in TRAVEL_STYLES:
        errors.append("Please choose a travel style.")
    if form["visibility"] not in VISIBILITIES:
        errors.append("Please choose who can see this trip.")

    # NFR-02: wrong input gets a 400 and a message, and the form keeps its values
    if errors:
        for e in errors:
            flash(e, "error")
        return show_home(form, 400)

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:

            # a traveler cannot be on two trips at the same time
            clash = find_overlapping_trip(cur, user_id, start_dt, end_dt)
            if clash:
                flash(
                    f"You already have a trip to {clash['city']} from "
                    f"{clash['start_date']:%d %b %Y} to {clash['end_date']:%d %b %Y}. "
                    "Trips can't overlap, choose other dates or edit that trip.",
                    "error",
                )
                return show_home(form, 400)

            cur.execute(
                """
                INSERT INTO Trip (user_id, destination_id, start_date, end_date,
                                  budget, travel_style, visibility)
                VALUES (%s, %s, %s, %s, %s, %s, %s);
                """,
                (
                    user_id,
                    form["destination_id"],
                    start_dt,
                    end_dt,
                    budget,
                    form["travel_style"],
                    form["visibility"],
                ),
            )
        conn.commit()
        flash("Trip added!", "success")
    except psycopg.Error as exc:
        conn.rollback()
        flash(f"Database error: {exc.diag.message_primary or exc}", "error")
        return show_home(form, 400)
    finally:
        conn.close()

    return redirect(url_for("trips.my_trips"))


@trips_bp.route("/my-trips", methods=["GET"])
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
                       d.latitude::float AS lat,
                       d.longitude::float AS lng,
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

    # pins for the my trips map, sorted by date so the dashed line goes in order
    map_points = []
    for t in sorted(trips_list, key=lambda t: t["start_date"]):
        map_points.append(
            {
                "city": t["city"],
                "country": t["country_name"],
                "lat": t["lat"],
                "lng": t["lng"],
                "dates": f"{t['start_date']:%d %b} – {t['end_date']:%d %b %Y}",
                "upcoming": t["is_upcoming"],
                "matches": sum(1 for m in t["matches"] if m["status"] == "accepted"),
                "url": url_for("trips.get_trip", trip_id=t["trip_id"]),
            }
        )

    return render_template("mytrips.html", trips=trips_list, map_points=map_points)


@trips_bp.route("/trips/<int:trip_id>/delete", methods=["POST"])
@login_required
def delete_trip(trip_id):
    user_id = session["user_id"]

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT user_id FROM Trip WHERE trip_id = %s;", (trip_id,))
            trip = cur.fetchone()
            if trip is None:
                abort(404)
            if trip["user_id"] != user_id:
                abort(403)

            cur.execute(
                "DELETE FROM Trip WHERE trip_id = %s AND user_id = %s;",
                (trip_id, user_id),
            )
        conn.commit()
    except psycopg.Error as exc:
        conn.rollback()
        flash(f"Database error: {exc.diag.message_primary or exc}", "error")
        return redirect(url_for("trips.my_trips"))
    finally:
        conn.close()

    flash("Trip deleted.", "success")
    return redirect(url_for("trips.my_trips"))


@trips_bp.route("/trips/<int:trip_id>/edit", methods=["GET", "POST"])
@login_required
def edit_trip(trip_id):
    user_id = session["user_id"]
    today = date.today()

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            # user_id = the logged-in user, so someone else's trip is simply "not found"
            cur.execute(
                """
                SELECT t.trip_id, t.start_date, t.end_date, t.budget, t.travel_style, t.visibility,
                       d.name AS city, c.name AS country_name
                FROM Trip t
                JOIN Destination d ON d.destination_id = t.destination_id
                JOIN Country c     ON c.country_id = d.country_id
                WHERE t.trip_id = %s AND t.user_id = %s;
                """,
                (trip_id, user_id),
            )
            trip = cur.fetchone()
            if trip is None:
                abort(404)
            if trip["end_date"] < today:
                flash("Past trips can't be edited.", "error")
                return redirect(url_for("trips.my_trips"))

            if request.method == "GET":
                return render_template(
                    "trip_edit.html",
                    trip=trip,
                    form=trip,
                    today=today,
                    travel_styles=TRAVEL_STYLES,
                    visibilities=VISIBILITIES,
                )

            f = request.form
            form = {
                "start_date": f.get("start_date", "").strip(),
                "end_date": f.get("end_date", "").strip(),
                "budget": f.get("budget", "").strip(),
                "travel_style": f.get("travel_style", ""),
                "visibility": f.get("visibility", ""),
            }
            errors = []

            try:
                start_dt = date.fromisoformat(form["start_date"])
                end_dt = date.fromisoformat(form["end_date"])
            except ValueError:
                start_dt = end_dt = None
                errors.append("Please enter valid start and end dates.")
            if start_dt and end_dt:
                if end_dt < start_dt:
                    errors.append("End date cannot be earlier than start date.")
                if end_dt < today:
                    errors.append("A trip can't end in the past.")
                # An ongoing trip may keep its old start date; a new start date can't be in the past.
                if start_dt < today and start_dt != trip["start_date"]:
                    errors.append("Start date can't be in the past.")

            budget, budget_error = read_budget(form["budget"])
            if budget_error:
                errors.append(budget_error)

            if form["travel_style"] not in TRAVEL_STYLES:
                errors.append("Please choose a travel style.")
            if form["visibility"] not in VISIBILITIES:
                errors.append("Please choose who can see this trip.")

            # Same rule as creating a trip; the trip itself is left out of the check.
            if not errors:
                clash = find_overlapping_trip(
                    cur, user_id, start_dt, end_dt, exclude_trip_id=trip_id
                )
                if clash:
                    errors.append(
                        f"These dates overlap your trip to {clash['city']} "
                        f"({clash['start_date']:%d %b %Y} to {clash['end_date']:%d %b %Y})."
                    )

            if errors:
                for e in errors:
                    flash(e, "error")
                return (
                    render_template(
                        "trip_edit.html",
                        trip=trip,
                        form=form,
                        today=today,
                        travel_styles=TRAVEL_STYLES,
                        visibilities=VISIBILITIES,
                    ),
                    400,
                )

            cur.execute(
                """
                UPDATE Trip
                SET start_date = %s, end_date = %s, budget = %s, travel_style = %s, visibility = %s
                WHERE trip_id = %s AND user_id = %s;
                """,
                (
                    start_dt,
                    end_dt,
                    budget,
                    form["travel_style"],
                    form["visibility"],
                    trip_id,
                    user_id,
                ),
            )
        conn.commit()
    except psycopg.Error as exc:
        conn.rollback()
        flash(f"Database error: {exc.diag.message_primary or exc}", "error")
        return redirect(url_for("trips.my_trips"))
    finally:
        conn.close()

    flash("Trip updated.", "success")
    return redirect(url_for("trips.my_trips"))
