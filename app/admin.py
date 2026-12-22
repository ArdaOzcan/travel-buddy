# Admin panel (FR-10)   Owner: Sungur Kayra İşler
# Admins manage the reference tables (Country, Destination, Interest) and user accounts.
# Every route checks the role in the database, not only in the session, so a user whose
# admin role was taken away loses access at once.

import psycopg
from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from .auth import admin_required
from .db import get_db_connection
from .reports import REASON_LABELS

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")

PAGE_LIMIT = 50
ROLES = ("user", "admin")
STATUSES = ("active", "passive", "suspended")
REPORT_STATUSES = ("open", "resolved", "dismissed")

# Q-05: users with the most serious open reports   Owner: Özgür Özcan
# same query as sql/queries/q05_reported_users.sql, change both together
URGENT_USERS_SQL = """
WITH open_reports AS (
    SELECT r.report_id,
           r.reporter_id,
           r.reported_user_id,
           r.reported_message_id,
           r.reason,
           r.created_at,
           CASE r.reason
               WHEN 'harassment'            THEN 3
               WHEN 'inappropriate_content' THEN 2
               WHEN 'fake_profile'          THEN 2
               ELSE 1                                   -- spam, other
           END AS severity
    FROM Report r
    WHERE r.status = 'open'
),
per_user AS (
    SELECT o.reported_user_id                 AS user_id,
           COUNT(*)                           AS open_reports,
           COUNT(DISTINCT o.reporter_id)      AS different_reporters,
           SUM(o.severity)                    AS severity_score,
           COUNT(*) FILTER (WHERE o.reason = 'harassment') AS harassment_reports,
           MIN(o.created_at)                  AS oldest_open_report,
           MAX(o.created_at)                  AS last_report_at
    FROM open_reports o
    GROUP BY o.reported_user_id
    HAVING COUNT(*) >= 3 OR SUM(o.severity) >= 4
),
reason_ranked AS (
    -- Most common reason per user (ties: the more serious reason wins)
    SELECT o.reported_user_id AS user_id,
           o.reason,
           ROW_NUMBER() OVER (
               PARTITION BY o.reported_user_id
               ORDER BY COUNT(*) DESC, MAX(o.severity) DESC, o.reason
           ) AS reason_rank
    FROM open_reports o
    WHERE o.reported_user_id IN (SELECT user_id FROM per_user)
    GROUP BY o.reported_user_id, o.reason
),
history AS (
    -- Reports about the same user that admins have already handled
    SELECT r.reported_user_id AS user_id,
           COUNT(*) FILTER (WHERE r.status = 'resolved')  AS past_resolved,
           COUNT(*) FILTER (WHERE r.status = 'dismissed') AS past_dismissed
    FROM Report r
    WHERE r.status <> 'open'
      AND r.reported_user_id IN (SELECT user_id FROM per_user)
    GROUP BY r.reported_user_id
),
ratings AS (
    SELECT rv.reviewed_user_id         AS user_id,
           ROUND(AVG(rv.rating), 2)    AS avg_rating,
           COUNT(*)                    AS review_count
    FROM Review rv
    WHERE rv.reviewed_user_id IN (SELECT user_id FROM per_user)
    GROUP BY rv.reviewed_user_id
)
SELECT DENSE_RANK() OVER (
           ORDER BY p.severity_score DESC, p.open_reports DESC, p.different_reporters DESC
       )                                               AS priority,
       u.user_id,
       u.first_name || ' ' || u.last_name              AS reported_user,
       u.account_status,
       p.open_reports,
       p.different_reporters,
       -- open reports about a message that still exists (deleted messages become NULL)
       (SELECT COUNT(*)
        FROM open_reports o
        JOIN Message m ON m.message_id = o.reported_message_id
        WHERE o.reported_user_id = p.user_id)          AS reported_messages,
       p.severity_score,
       rr.reason                                       AS most_common_reason,
       COALESCE(h.past_resolved, 0)                    AS past_resolved,
       COALESCE(h.past_dismissed, 0)                   AS past_dismissed,
       rt.avg_rating,
       COALESCE(rt.review_count, 0)                    AS review_count,
       (CURRENT_DATE - p.oldest_open_report::DATE)     AS days_waiting,
       p.last_report_at,
       CASE
           WHEN u.account_status = 'suspended'                          THEN 'already suspended'
           WHEN p.harassment_reports >= 2
             OR p.severity_score >= 6
             OR COALESCE(h.past_resolved, 0) >= 1                       THEN 'suspend'
           WHEN p.different_reporters >= 2                              THEN 'warn'
           ELSE 'review'
       END                                             AS suggested_action
FROM per_user p
JOIN "User" u            ON u.user_id   = p.user_id
LEFT JOIN reason_ranked rr ON rr.user_id = p.user_id AND rr.reason_rank = 1
LEFT JOIN history h      ON h.user_id   = p.user_id
LEFT JOIN ratings rt     ON rt.user_id  = p.user_id
ORDER BY priority, p.last_report_at DESC
LIMIT 25;
"""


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


# ---------------------------------------------------------------- reports


@admin_bp.route("/reports", methods=["GET"])
@admin_required
def reports():
    status = request.args.get("status", "open")
    if status not in REPORT_STATUSES and status != "all":
        status = "open"
    reported_id = request.args.get(
        "user", type=int
    )  # optional: only the reports about one user

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT r.report_id, r.reason, r.description, r.status, r.admin_notes, r.created_at,
                       r.reporter_id,
                       rep.first_name || ' ' || rep.last_name AS reporter_name,
                       r.reported_user_id,
                       tgt.first_name || ' ' || tgt.last_name AS reported_name,
                       tgt.email          AS reported_email,
                       tgt.account_status AS reported_status,
                       msg.content        AS message_content,
                       h.first_name || ' ' || h.last_name AS handled_by_name
                FROM Report r
                JOIN "User" rep    ON rep.user_id = r.reporter_id
                JOIN "User" tgt    ON tgt.user_id = r.reported_user_id
                LEFT JOIN Message msg ON msg.message_id = r.reported_message_id
                LEFT JOIN "User" h    ON h.user_id = r.handled_by
                WHERE (%(status)s = 'all' OR r.status = %(status)s)
                  AND (%(uid)s::int IS NULL OR r.reported_user_id = %(uid)s::int)
                ORDER BY r.created_at DESC
                LIMIT %(lim)s;
                """,
                {"status": status, "uid": reported_id, "lim": PAGE_LIMIT},
            )
            rows = cur.fetchall()

            cur.execute("SELECT status, COUNT(*) AS n FROM Report GROUP BY status;")
            counts = {row["status"]: row["n"] for row in cur.fetchall()}

            # the urgent list is about open reports, so it is only on that view
            urgent = None
            if status == "open" and reported_id is None:
                cur.execute(URGENT_USERS_SQL)
                urgent = cur.fetchall()
    finally:
        conn.close()

    return render_template(
        "admin_reports.html",
        reports=rows,
        urgent=urgent,
        status=status,
        reported_id=reported_id,
        counts=counts,
        statuses=REPORT_STATUSES,
        reason_labels=REASON_LABELS,
        limit=PAGE_LIMIT,
    )


@admin_bp.route("/reports/<int:report_id>/handle", methods=["POST"])
@admin_required
def handle_report(report_id):
    f = request.form
    back = redirect(
        url_for(
            "admin.reports", status=f.get("filter", "open"), user=f.get("user") or None
        )
    )

    new_status = f.get("status", "")
    notes = f.get("admin_notes", "").strip() or None
    if new_status not in REPORT_STATUSES:
        flash("Please choose a valid status.", "error")
        return back
    if notes and len(notes) > 1000:
        flash("Admin notes can be at most 1000 characters.", "error")
        return back

    # The admin who closes the report is saved in handled_by; reopening clears it.
    handled_by = None if new_status == "open" else session["user_id"]
    _run_write(
        """
        UPDATE Report
        SET status = %s, admin_notes = %s, handled_by = %s
        WHERE report_id = %s;
        """,
        (new_status, notes, handled_by, report_id),
        "Report updated.",
    )
    return back


@admin_bp.route("/reports/<int:report_id>/remove-message", methods=["POST"])
@admin_required
def remove_reported_message(report_id):
    """FR-09: deletes the reported message and closes the report in one transaction."""
    f = request.form
    back = redirect(
        url_for(
            "admin.reports", status=f.get("filter", "open"), user=f.get("user") or None
        )
    )

    notes = f.get("admin_notes", "").strip() or "The reported message was removed."
    if len(notes) > 1000:
        flash("Admin notes can be at most 1000 characters.", "error")
        return back

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            # reported_message_id becomes NULL by itself (ON DELETE SET NULL), the report stays
            cur.execute(
                """
                DELETE FROM Message
                WHERE message_id = (SELECT reported_message_id
                                    FROM Report
                                    WHERE report_id = %s);
                """,
                (report_id,),
            )
            removed = cur.rowcount > 0

            if removed:
                cur.execute(
                    """
                    UPDATE Report
                    SET status = 'resolved', admin_notes = %s, handled_by = %s
                    WHERE report_id = %s;
                    """,
                    (notes, session["user_id"], report_id),
                )
        conn.commit()
    except psycopg.Error as exc:
        conn.rollback()
        flash(_db_error_message(exc), "error")
        return back
    finally:
        conn.close()

    if removed:
        flash("Message removed and report resolved.", "success")
    else:
        flash("This message no longer exists.", "error")
    return back
