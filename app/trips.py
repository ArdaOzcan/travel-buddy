import psycopg
from flask import Blueprint, flash, redirect, render_template, request, url_for

from .db import get_db_connection

trips_bp = Blueprint("trips", __name__)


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
