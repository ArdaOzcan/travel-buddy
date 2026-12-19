# User reports   Owner: Mert Yaşar (Report table: Özgür Özcan)
# A user can report another traveler (optionally one of their chat messages), see their own
# reports, and edit or withdraw a report while it is still open. Once an admin has handled
# it (resolved / dismissed) the report is locked



import psycopg
from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for

from .auth import login_required
from .db import get_db_connection

reports_bp = Blueprint("reports", __name__)

REASONS = [
    ("spam", "Spam"),
    ("harassment", "Harassment"),
    ("inappropriate_content", "Inappropriate content"),
    ("fake_profile", "Fake profile"),
    ("other", "Other"),
]
REASON_LABELS = dict(REASONS)
MAX_DESCRIPTION_LENGTH = 1000


def read_form():
    # returns (reason, description, error message or None)

    reason = request.form.get("reason", "")
    description = request.form.get("description", "").strip() or None

    if reason not in REASON_LABELS:
        return reason, description, "Please choose a reason."
    if description and len(description) > MAX_DESCRIPTION_LENGTH:
        return reason, description, f"Description can be at most {MAX_DESCRIPTION_LENGTH} characters."
    if reason == "other" and not description:
        return reason, description, 'Please describe the problem when you choose "Other".'
    return reason, description, None


def load_user(cur, user_id):
    cur.execute(
        """
        SELECT user_id, first_name || ' ' || last_name AS name
        FROM "User"
        WHERE user_id = %s;
        """,
        (user_id,),
    )
    return cur.fetchone()


def load_message(cur, message_id, reporter_id, reported_id):
    # A message can be reported only if the reported user wrote it in a chat of the reporter


    if message_id is None:
        return None
    
    cur.execute(
        """
        SELECT msg.message_id, msg.content, msg.sent_at
        FROM Message msg
        JOIN Match m ON m.match_id = msg.match_id
        JOIN Trip t1 ON t1.trip_id = m.requester_trip_id
        JOIN Trip t2 ON t2.trip_id = m.target_trip_id
        WHERE msg.message_id = %s
          AND msg.sender_id = %s
          AND %s IN (t1.user_id, t2.user_id);
        """,
        (message_id, reported_id, reporter_id),
    )

    return cur.fetchone()


@reports_bp.route("/users/<int:user_id>/report", methods=["GET", "POST"])
@login_required
def new_report(user_id):
    reporter_id = session["user_id"]
    if user_id == reporter_id:
        flash("You cannot report yourself.", "error")
        return redirect(url_for("profile.profile", user_id=user_id))

    message_id = request.values.get("message_id", type=int)  

    connection = get_db_connection()

    try:
        with connection.cursor() as cur:
            reported = load_user(cur, user_id)
            if reported is None:
                abort(404)

            # Only one open report per traveler, send the user to the one they already have
            cur.execute(
                """
                SELECT report_id
                FROM Report
                WHERE reporter_id = %s AND reported_user_id = %s AND status = 'open';
                """,
                (reporter_id, user_id),
            )
            existing = cur.fetchone()
            if existing:
                flash("You already have an open report about this traveler. You can edit it here.", "error")
                return redirect(url_for("reports.edit_report", report_id=existing["report_id"]))

            message = load_message(cur, message_id, reporter_id, user_id)


            if request.method == "GET":
                return render_template(
                    "report_form.html",
                    reported=reported,
                    message=message,
                    report=None,
                    form={},
                    reasons=REASONS,
                    max_length=MAX_DESCRIPTION_LENGTH,
                )

            reason, description, error = read_form()
            if error:
                flash(error, "error")
                return render_template(
                    "report_form.html",
                    reported=reported,
                    message=message,
                    report=None,
                    form={"reason": reason, "description": description},
                    reasons=REASONS,
                    max_length=MAX_DESCRIPTION_LENGTH,
                )

            cur.execute(
                """
                INSERT INTO Report (reporter_id, reported_user_id, reported_message_id, reason, description)
                VALUES (%s, %s, %s, %s, %s);
                """,
                (reporter_id, user_id, message["message_id"] if message else None, reason, description),
            )
        connection.commit()

    except psycopg.Error as exc:
        connection.rollback()
        flash(f"Database error: {exc.diag.message_primary}", "error")
        return redirect(url_for("profile.profile", user_id=user_id))
    
    finally:
        connection.close()

    flash("Thank you. We'll review your report shortly.", "success")
    return redirect(url_for("reports.my_reports"))


@reports_bp.route("/reports", methods=["GET"])
@login_required
def my_reports():
    reporter_id = session["user_id"]

    connection = get_db_connection()

    try:
        with connection.cursor() as cur:
            cur.execute(
                """
                SELECT r.report_id,
                       r.reason,
                       r.description,
                       r.status,
                       r.admin_notes,
                       r.created_at,
                       r.reported_user_id,
                       u.first_name || ' ' || u.last_name AS reported_name,
                       msg.content AS message_content
                FROM Report r
                JOIN "User" u ON u.user_id = r.reported_user_id
                LEFT JOIN Message msg ON msg.message_id = r.reported_message_id
                WHERE r.reporter_id = %s
                ORDER BY (r.status = 'open') DESC, r.created_at DESC;
                """,
                (reporter_id,),
            )

            reports = cur.fetchall()
    finally:
        connection.close()


    return render_template("my_reports.html", reports=reports, reason_labels=REASON_LABELS)



@reports_bp.route("/reports/<int:report_id>/edit", methods=["GET", "POST"])
@login_required
def edit_report(report_id):
    reporter_id = session["user_id"]

    connection = get_db_connection()

    try:
        with connection.cursor() as cur:
            # reporter_id = the logged in user
            cur.execute(
                """
                SELECT report_id, reported_user_id, reported_message_id, reason, description, status
                FROM Report
                WHERE report_id = %s AND reporter_id = %s;
                """,
                (report_id, reporter_id),
            )
            report = cur.fetchone()

            if report is None:
                abort(404)
            if report["status"] != "open":
                flash("This report has already been reviewed by an admin and can't be changed.", "error")
                return redirect(url_for("reports.my_reports"))

            reported = load_user(cur, report["reported_user_id"])
            message = load_message(
                cur, report["reported_message_id"], reporter_id, report["reported_user_id"]
            )

            if request.method == "GET":
                return render_template(
                    "report_form.html",
                    reported=reported,
                    message=message,
                    report=report,
                    form=report,
                    reasons=REASONS,
                    max_length=MAX_DESCRIPTION_LENGTH,
                )

            reason, description, error = read_form()
            if error:

                flash(error, "error")
                return render_template(
                    "report_form.html",
                    reported=reported,
                    message=message,
                    report=report,
                    form={"reason": reason, "description": description},
                    reasons=REASONS,
                    max_length=MAX_DESCRIPTION_LENGTH,
                )

            # status = open again here: if an admin handled it a second ago, nothing changes
            cur.execute(
                """
                UPDATE Report
                SET reason = %s, description = %s
                WHERE report_id = %s AND reporter_id = %s AND status = 'open';
                """,
                (reason, description, report_id, reporter_id),
            )
            updated = cur.rowcount > 0

        connection.commit()

    except psycopg.Error as exc:
        connection.rollback()
        flash(f"Database error: {exc.diag.message_primary}", "error")
        return redirect(url_for("reports.my_reports"))
    
    finally:
        connection.close()

    if updated:
        flash("Your report has been updated.", "success")
    else:
        flash("This report has already been reviewed by an admin and can't be changed.", "error")
    return redirect(url_for("reports.my_reports"))


@reports_bp.route("/reports/<int:report_id>/withdraw", methods=["POST"])
@login_required
def withdraw_report(report_id):
    reporter_id = session["user_id"]

    connection = get_db_connection()
    try:
        with connection.cursor() as cur:
            cur.execute(
                """
                DELETE FROM Report
                WHERE report_id = %s AND reporter_id = %s AND status = 'open';
                """,
                (report_id, reporter_id),
            )
            deleted = cur.rowcount > 0
        connection.commit()

    except psycopg.Error as exc:
        connection.rollback()
        flash(f"Database error: {exc.diag.message_primary}", "error")
        return redirect(url_for("reports.my_reports"))
    
    finally:
        connection.close()

    if deleted:
        flash("Your report has been withdrawn.", "success")
    else:
        flash("Only your own open reports can be withdrawn.", "error")
    return redirect(url_for("reports.my_reports"))