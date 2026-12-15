# Admin panel (FR-10)   Owner: Sungur Kayra İşler
# Admins manage the reference tables (Country, Destination, Interest) and user accounts.
# Every route checks the role in the database, not only in the session, so a user whose
# admin role was taken away loses access at once.

from functools import wraps

import psycopg
from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from .db import get_db_connection

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")

PAGE_LIMIT = 50
ROLES = ("user", "admin")
STATUSES = ("active", "passive", "suspended")


def admin_required(view_func):
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        user_id = session.get("user_id")
        if user_id is None:
            flash("Please log in first.", "error")
            return redirect(url_for("auth.login"))

        conn = get_db_connection()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    'SELECT role, account_status FROM "User" WHERE user_id = %s;',
                    (user_id,),
                )
                me = cur.fetchone()
        finally:
            conn.close()

        if me is None or me["role"] != "admin" or me["account_status"] != "active":
            flash("This page is only for administrators.", "error")
            return redirect(url_for("trips.index"))
        return view_func(*args, **kwargs)

    return wrapped


def _db_error_message(exc):
    """Turns a PostgreSQL constraint error into a message for the admin."""
    constraint = getattr(exc.diag, "constraint_name", None) or ""
    if isinstance(exc, psycopg.errors.ForeignKeyViolation):
        return "This row is still used by other records, so it cannot be deleted."
    if isinstance(exc, psycopg.errors.UniqueViolation):
        return f"This value already exists ({constraint})."
    if isinstance(exc, psycopg.errors.CheckViolation):
        return f"A value is not valid ({constraint})."
    if isinstance(exc, psycopg.errors.NotNullViolation):
        return "A required field is empty."
    return f"Database error: {exc.diag.message_primary or exc}"


def _run_write(sql, params, success_message):
    """Runs one INSERT / UPDATE / DELETE and reports the result with a flash message."""
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            changed = cur.rowcount
        conn.commit()
    except psycopg.Error as exc:
        conn.rollback()
        flash(_db_error_message(exc), "error")
        return
    finally:
        conn.close()

    if changed:
        flash(success_message, "success")
    else:
        flash("Nothing was changed. The row may no longer exist.", "error")


# ---------------------------------------------------------------- dashboard


@admin_bp.route("", methods=["GET"])
@admin_required
def dashboard():
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT (SELECT COUNT(*) FROM Country)     AS countries,
                       (SELECT COUNT(*) FROM Destination) AS destinations,
                       (SELECT COUNT(*) FROM Interest)    AS interests,
                       (SELECT COUNT(*) FROM "User")      AS users,
                       (SELECT COUNT(*) FROM "User" WHERE role = 'admin')               AS admins,
                       (SELECT COUNT(*) FROM "User" WHERE account_status = 'suspended') AS suspended,
                       (SELECT COUNT(*) FROM Report WHERE status = 'open')              AS open_reports;
                """)
            stats = cur.fetchone()
    finally:
        conn.close()
    return render_template("admin_dashboard.html", stats=stats)


# ---------------------------------------------------------------- countries


@admin_bp.route("/countries", methods=["GET"])
@admin_required
def countries():
    q = request.args.get("q", "").strip()
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT c.country_id, c.name, c.iso2_code, c.iso3_code,
                       COUNT(d.destination_id) AS destination_count
                FROM Country c
                LEFT JOIN Destination d ON d.country_id = c.country_id
                WHERE %(q)s = ''
                   OR c.name ILIKE %(pattern)s
                   OR c.iso2_code = UPPER(%(q)s)
                   OR c.iso3_code = UPPER(%(q)s)
                GROUP BY c.country_id
                ORDER BY c.name;
                """,
                {"q": q, "pattern": f"%{q}%"},
            )
            rows = cur.fetchall()
    finally:
        conn.close()
    return render_template("admin_countries.html", countries=rows, q=q)


@admin_bp.route("/countries", methods=["POST"])
@admin_required
def add_country():
    f = request.form
    _run_write(
        "INSERT INTO Country (name, iso2_code, iso3_code) VALUES (%s, %s, %s);",
        (
            f.get("name", "").strip(),
            f.get("iso2_code", "").strip().upper(),
            f.get("iso3_code", "").strip().upper(),
        ),
        "Country added.",
    )
    return redirect(url_for("admin.countries", q=f.get("q", "")))


@admin_bp.route("/countries/<int:country_id>/update", methods=["POST"])
@admin_required
def update_country(country_id):
    f = request.form
    _run_write(
        """
        UPDATE Country
        SET name = %s, iso2_code = %s, iso3_code = %s
        WHERE country_id = %s;
        """,
        (
            f.get("name", "").strip(),
            f.get("iso2_code", "").strip().upper(),
            f.get("iso3_code", "").strip().upper(),
            country_id,
        ),
        "Country updated.",
    )
    return redirect(url_for("admin.countries", q=f.get("q", "")))


@admin_bp.route("/countries/<int:country_id>/delete", methods=["POST"])
@admin_required
def delete_country(country_id):
    # Destination.country_id is ON DELETE RESTRICT: a country with destinations is refused.
    _run_write(
        "DELETE FROM Country WHERE country_id = %s;", (country_id,), "Country deleted."
    )
    return redirect(url_for("admin.countries", q=request.form.get("q", "")))


# ---------------------------------------------------------------- destinations


@admin_bp.route("/destinations", methods=["GET"])
@admin_required
def destinations():
    q = request.args.get("q", "").strip()
    country_id = request.args.get("country_id", type=int)
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT country_id, name FROM Country ORDER BY name;")
            all_countries = cur.fetchall()
            cur.execute(
                """
                SELECT d.destination_id, d.name, d.region, d.latitude, d.longitude,
                       c.name AS country,
                       (SELECT COUNT(*) FROM Trip t     WHERE t.destination_id = d.destination_id) AS trip_count,
                       (SELECT COUNT(*) FROM Activity a WHERE a.destination_id = d.destination_id) AS activity_count
                FROM Destination d
                JOIN Country c ON c.country_id = d.country_id
                WHERE (%(q)s = '' OR d.name ILIKE %(pattern)s)
                  AND (%(cid)s::int IS NULL OR d.country_id = %(cid)s::int)
                ORDER BY d.name, c.name
                LIMIT %(lim)s;
                """,
                {"q": q, "pattern": f"%{q}%", "cid": country_id, "lim": PAGE_LIMIT},
            )
            rows = cur.fetchall()
    finally:
        conn.close()
    return render_template(
        "admin_destinations.html",
        destinations=rows,
        countries=all_countries,
        q=q,
        country_id=country_id,
        limit=PAGE_LIMIT,
    )


def _destination_values(f):
    try:
        lat = float(f.get("latitude", ""))
        lng = float(f.get("longitude", ""))
    except ValueError:
        return None
    return (f.get("name", "").strip(), f.get("region", "").strip() or None, lat, lng)


@admin_bp.route("/destinations", methods=["POST"])
@admin_required
def add_destination():
    f = request.form
    values = _destination_values(f)
    if values is None:
        flash("Latitude and longitude must be numbers.", "error")
    else:
        _run_write(
            """
            INSERT INTO Destination (country_id, name, region, latitude, longitude)
            VALUES (%s, %s, %s, %s, %s);
            """,
            (f.get("country_id", type=int),) + values,
            "Destination added.",
        )
    return redirect(url_for("admin.destinations", q=f.get("name", "").strip()))


@admin_bp.route("/destinations/<int:destination_id>/update", methods=["POST"])
@admin_required
def update_destination(destination_id):
    f = request.form
    values = _destination_values(f)
    if values is None:
        flash("Latitude and longitude must be numbers.", "error")
    else:
        _run_write(
            """
            UPDATE Destination
            SET name = %s, region = %s, latitude = %s, longitude = %s
            WHERE destination_id = %s;
            """,
            values + (destination_id,),
            "Destination updated.",
        )
    return redirect(url_for("admin.destinations", q=f.get("q", "")))


@admin_bp.route("/destinations/<int:destination_id>/delete", methods=["POST"])
@admin_required
def delete_destination(destination_id):
    # Trip and Activity use ON DELETE RESTRICT, so a city that is still used is refused.
    _run_write(
        "DELETE FROM Destination WHERE destination_id = %s;",
        (destination_id,),
        "Destination deleted.",
    )
    return redirect(url_for("admin.destinations", q=request.form.get("q", "")))


# ---------------------------------------------------------------- interests


@admin_bp.route("/interests", methods=["GET"])
@admin_required
def interests():
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT i.interest_id, i.name, i.description,
                       COUNT(ui.user_id) AS user_count
                FROM Interest i
                LEFT JOIN UserInterest ui ON ui.interest_id = i.interest_id
                GROUP BY i.interest_id
                ORDER BY i.name;
                """)
            rows = cur.fetchall()
    finally:
        conn.close()
    return render_template("admin_interests.html", interests=rows)


@admin_bp.route("/interests", methods=["POST"])
@admin_required
def add_interest():
    f = request.form
    _run_write(
        "INSERT INTO Interest (name, description) VALUES (%s, %s);",
        (f.get("name", "").strip(), f.get("description", "").strip() or None),
        "Interest added.",
    )
    return redirect(url_for("admin.interests"))


@admin_bp.route("/interests/<int:interest_id>/update", methods=["POST"])
@admin_required
def update_interest(interest_id):
    f = request.form
    _run_write(
        "UPDATE Interest SET name = %s, description = %s WHERE interest_id = %s;",
        (
            f.get("name", "").strip(),
            f.get("description", "").strip() or None,
            interest_id,
        ),
        "Interest updated.",
    )
    return redirect(url_for("admin.interests"))


@admin_bp.route("/interests/<int:interest_id>/delete", methods=["POST"])
@admin_required
def delete_interest(interest_id):
    # UserInterest uses ON DELETE CASCADE: the interest is also removed from user profiles.
    _run_write(
        "DELETE FROM Interest WHERE interest_id = %s;",
        (interest_id,),
        "Interest deleted.",
    )
    return redirect(url_for("admin.interests"))


# ---------------------------------------------------------------- users


@admin_bp.route("/users", methods=["GET"])
@admin_required
def users():
    q = request.args.get("q", "").strip()
    status = request.args.get("status", "")
    role = request.args.get("role", "")
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT u.user_id, u.email,
                       u.first_name || ' ' || u.last_name AS full_name,
                       u.role, u.account_status, u.created_at,
                       COUNT(r.report_id) FILTER (WHERE r.status = 'open') AS open_reports,
                       COUNT(r.report_id)                                  AS all_reports
                FROM "User" u
                LEFT JOIN Report r ON r.reported_user_id = u.user_id
                WHERE (%(q)s = ''
                       OR u.email ILIKE %(pattern)s
                       OR (u.first_name || ' ' || u.last_name) ILIKE %(pattern)s)
                  AND (%(status)s = '' OR u.account_status = %(status)s)
                  AND (%(role)s = '' OR u.role = %(role)s)
                GROUP BY u.user_id
                ORDER BY open_reports DESC, u.user_id
                LIMIT %(lim)s;
                """,
                {
                    "q": q,
                    "pattern": f"%{q}%",
                    "status": status,
                    "role": role,
                    "lim": PAGE_LIMIT,
                },
            )
            rows = cur.fetchall()
    finally:
        conn.close()
    return render_template(
        "admin_users.html",
        users=rows,
        q=q,
        status=status,
        role=role,
        roles=ROLES,
        statuses=STATUSES,
        limit=PAGE_LIMIT,
    )


@admin_bp.route("/users/<int:user_id>/update", methods=["POST"])
@admin_required
def update_user(user_id):
    f = request.form
    back = redirect(url_for("admin.users", q=f.get("q", "")))
    if user_id == session["user_id"]:
        flash("You cannot change your own role or status.", "error")
        return back
    _run_write(
        'UPDATE "User" SET role = %s, account_status = %s WHERE user_id = %s;',
        (f.get("role", ""), f.get("account_status", ""), user_id),
        "User account updated.",
    )
    return back


@admin_bp.route("/users/<int:user_id>/delete", methods=["POST"])
@admin_required
def delete_user(user_id):
    back = redirect(url_for("admin.users", q=request.form.get("q", "")))
    if user_id == session["user_id"]:
        flash("You cannot delete your own account here.", "error")
        return back
    # Trips, matches, messages, activities and reviews of the user are removed by
    # ON DELETE CASCADE; reports they handled keep the report with handled_by = NULL.
    _run_write(
        'DELETE FROM "User" WHERE user_id = %s;', (user_id,), "User account deleted."
    )
    return back
