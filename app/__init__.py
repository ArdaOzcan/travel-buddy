import os
import bcrypt

import psycopg
from flask import Flask, flash, redirect, render_template, request, url_for, session, abort

from .db import get_db_connection


def create_app():
    app = Flask(__name__)
    app.secret_key = os.getenv("JWT_SECRET_KEY", "dev-secret-key")

    @app.route("/", methods=["GET"])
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
                        ORDER BY t.start_date ASC;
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
                        ORDER BY t.start_date ASC;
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

    @app.route("/trips", methods=["POST"])
    def create_trip():
        traveler_email = request.form.get("traveler_email", "").strip().lower()
        destination_id = request.form.get("destination_id", "").strip()
        start_date = request.form.get("start_date", "").strip()
        end_date = request.form.get("end_date", "").strip()
        travel_style = request.form.get("travel_style", "budget").strip()

        if not all([traveler_email, destination_id, start_date, end_date]):
            flash("All fields are required.", "error")
            return redirect(url_for("index"))

        conn = get_db_connection()
        try:
            with conn.cursor() as cur:
                cur.execute('SELECT user_id FROM "User" WHERE email = %s;', (traveler_email,))
                user = cur.fetchone()
                if user is None:
                    flash("No user with this e-mail.", "error")
                    return redirect(url_for("index"))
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

        return redirect(url_for("index"))

    @app.route("/trips/<int:trip_id>/delete", methods=["POST"])
    def delete_trip(trip_id):
        conn = get_db_connection()
        try:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM Trip WHERE trip_id = %s;", (trip_id,))
            conn.commit()
            flash("Trip deleted.", "success")
        finally:
            conn.close()

        return redirect(url_for("index"))



    @app.route("/register", methods=["GET", "POST"])
    def register():
        if request.method == "GET":
            return render_template("register.html")

        # 1- read from form 
        first_name = request.form.get("first_name", "").strip()
        last_name = request.form.get("last_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")


        # 2- check for any missing 
        if not all([first_name, last_name, email, password]):
            flash("All fields are required.", "error")
            return redirect(url_for("register"))

        # 3- hash the password
        password_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

        # 4- add to database
        connection = get_db_connection()
        try:
            with connection.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO "User" (email, password_hash, first_name, last_name)
                    VALUES (%s, %s, %s, %s)
                    RETURNING user_id;
                    """,
                    (email, password_hash, first_name, last_name)
                )

                new_user = cur.fetchone()
            connection.commit()

        except psycopg.errors.UniqueViolation:
            connection.rollback()
            flash("This e-mail is already registerd.", "error")
            return redirect(url_for("register"))

        except psycopg.Error as exc:
            connection.rollback()
            flash(f"Database error: {exc.diag.message_primary}", "error")
            return redirect(url_for("register"))

        finally:
            connection.close()


        # 5- success, go back to form
        flash(f"Account created! Your user id is {new_user['user_id']}.", "success")
        return redirect(url_for("login"))



    @app.route("/login", methods=["GET", "POST"])
    def login():

        if request.method == "GET":
            return render_template("login.html")


        # 1- read from form
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password:
            flash("E-mail and password are required.", "error")
            return redirect(url_for("login"))


        # 2- find the user by email
        connection = get_db_connection()
        try:
            with connection.cursor() as cur:
                cur.execute(
                    """
                    SELECT user_id, first_name, password_hash, role, account_status
                    FROM "User"
                    WHERE email = %s;
                    """,
                    (email,)    # , is added to make tuple
                )

                user = cur.fetchone()
        finally:
            connection.close()


        # 3- check the password
        password_ok = False
        if user is not None:
            try:
                password_ok = bcrypt.checkpw(password.encode("utf-8"), user["password_hash"].encode("utf-8"))
            except ValueError:
                password_ok = False

        if not password_ok:
            flash("Wrong e-mail or password.", "error")
            return redirect(url_for("login"))


        # 4- suspended accounts can not login
        if user["account_status"] == "suspended":
            flash("This account is suspended.", "error")
            return redirect(url_for("login"))

        # 5- remember the user
        session["user_id"] = user["user_id"]
        session["first_name"] = user["first_name"]
        session["role"] = user["role"]
        flash(f"Welcome, {user['first_name']}!", "success")

        return redirect(url_for("index"))


    @app.route("/logout", methods=["POST"])
    def logout():
        session.clear()
        flash("You have been logged out.", "success")
        return redirect(url_for("login"))



    @app.route("/users/<int:user_id>", methods=["GET"])
    def profile(user_id):
        connection = get_db_connection()
        try:
            with connection.cursor() as cur:

                #1 - user info + average rating + number of reviews
                cur.execute(
                    """
                    SELECT u.user_id, u.first_name, u.last_name, u.bio, u.travel_style, 
                            ROUND(AVG(r.rating), 2) AS avg_rating,
                            COUNT(r.review_id) AS review_count
                    FROM "User" u
                    LEFT JOIN Review r ON r.reviewed_user_id = u.user_id
                    WHERE u.user_id = %s
                    GROUP BY u.user_id;
                    """,
                    (user_id,)
                )

                user = cur.fetchone()

                cur.execute(
                    """
                    SELECT r.rating, r.comment, r.created_at,
                           w.user_id AS reviewer_id,
                           w.first_name || ' ' || w.last_name AS reviewer_name
                    FROM Review r
                    JOIN "User" w ON w.user_id = r.reviewer_id
                    WHERE r.reviewed_user_id = %s
                    ORDER BY r.created_at DESC;
                    """,
                    (user_id,)
                )

                reviews = cur.fetchall()
        finally:
            connection.close()

        if user is None:
            abort(404, description="User can not be found.")

        return render_template("profile.html", user=user, reviews=reviews)


    return app
