from datetime import datetime
from decimal import Decimal, InvalidOperation

import psycopg
from flask import (
    Blueprint,
    abort,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from .auth import login_required
from .db import get_db_connection

activity_bp = Blueprint("activity", __name__)

ALLOWED_ACTIVITY_STATUSES = {"active", "cancelled", "completed"}


def _parse_datetime(value: str):
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _parse_cost(value: str):
    if not value:
        return None, None
    try:
        cost = Decimal(value)
        if cost < 0:
            return None, "Estimated cost cannot be negative."
        return cost, None
    except InvalidOperation:
        return None, "Please enter a valid estimated cost."


@activity_bp.route("/activities", methods=["GET"])
def list_activities():
    return _render_activities()


def _redirect_after_action(activity_id: int, default_endpoint: str = "activity.list_activities"):
    next_page = request.form.get("next", "").strip()
    if next_page == "detail":
        return redirect(url_for("activity.activity_detail", activity_id=activity_id))
    if next_page == "activities":
        return redirect(url_for("activity.list_activities"))
    if next_page == "notifications":
        return redirect(url_for("notifications.index"))
    return redirect(url_for(default_endpoint))


def _show_form_again(target):
    """After a form error: show the page again with that form open and the typed values kept.
    target is "new" for the create form, or the activity_id of the edit window."""
    form_data = {"target": target, **request.form.to_dict()}
    if request.form.get("next", "").strip() == "detail" and isinstance(target, int):
        return _render_activity_detail(target, form_data, 400)
    return _render_activities(form_data, 400)


def _render_activities(activity_form=None, status_code=200):
    viewer_id = session.get("user_id")
    row_limit = 25 if viewer_id is None else 100

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT a.activity_id,
                       a.organizer_id,
                       a.destination_id,
                       a.title,
                       a.description,
                       a.start_time,
                       a.end_time,
                       a.meeting_point,
                       a.estimated_cost,
                       a.max_participants,
                       a.status,
                       a.created_at,
                       d.name   AS city,
                       d.region AS region,
                       c.name   AS country_name,
                       u.first_name || ' ' || u.last_name AS organizer_name,
                       COALESCE(pc.joined_count, 0)       AS joined_count,
                       COALESCE(pend.pending_count, 0)    AS pending_count,
                       my_ap.status                       AS my_status
                FROM Activity a
                JOIN Destination d ON d.destination_id = a.destination_id
                JOIN Country c     ON c.country_id = d.country_id
                JOIN "User" u      ON u.user_id = a.organizer_id
                LEFT JOIN (
                    SELECT activity_id, COUNT(*) AS joined_count
                    FROM ActivityParticipant
                    WHERE status = 'joined'
                    GROUP BY activity_id
                ) pc ON pc.activity_id = a.activity_id
                LEFT JOIN (
                    SELECT activity_id, COUNT(*) AS pending_count
                    FROM ActivityParticipant
                    WHERE status = 'pending'
                    GROUP BY activity_id
                ) pend ON pend.activity_id = a.activity_id
                LEFT JOIN ActivityParticipant my_ap
                       ON my_ap.activity_id = a.activity_id
                      AND my_ap.user_id = %(viewer_id)s
                WHERE (
                    %(viewer_id)s IS NULL
                    AND a.status = 'active'
                    AND a.start_time >= CURRENT_TIMESTAMP
                    AND u.account_status <> 'suspended'
                )
                OR (
                    %(viewer_id)s IS NOT NULL
                    AND (
                        a.organizer_id = %(viewer_id)s
                        OR my_ap.status IN ('joined', 'pending', 'rejected')
                        OR (
                            a.status = 'active'
                            AND a.start_time >= CURRENT_TIMESTAMP
                            AND u.account_status <> 'suspended'
                            AND a.destination_id IN (
                                SELECT t.destination_id
                                FROM Trip t
                                WHERE t.user_id = %(viewer_id)s
                            )
                        )
                    )
                )
                ORDER BY
                    (%(viewer_id)s IS NOT NULL AND a.organizer_id = %(viewer_id)s) DESC,
                    (%(viewer_id)s IS NOT NULL AND COALESCE(my_ap.status IN ('joined', 'pending'), FALSE)) DESC,
                    (a.status = 'active') DESC,
                    a.start_time ASC,
                    a.activity_id DESC
                LIMIT %(limit)s;
                """,
                {"viewer_id": viewer_id, "limit": row_limit},
            )
            activities = cur.fetchall()

            user_trips = []
            if viewer_id is not None:
                cur.execute(
                    """
                    SELECT t.trip_id,
                           t.destination_id,
                           t.start_date,
                           t.end_date,
                           d.name AS city,
                           c.name AS country_name
                    FROM Trip t
                    JOIN Destination d ON d.destination_id = t.destination_id
                    JOIN Country c     ON c.country_id = d.country_id
                    WHERE t.user_id = %s
                    ORDER BY t.start_date DESC;
                    """,
                    (viewer_id,),
                )
                user_trips = cur.fetchall()
    except psycopg.Error as exc:
        flash(f"Database error: {exc.diag.message_primary or exc}", "error")
        return redirect(url_for("trips.index"))
    finally:
        conn.close()

    return (
        render_template(
            "activity.html",
            activities=activities,
            user_trips=user_trips,
            viewer_id=viewer_id,
            activity_form=activity_form,
        ),
        status_code,
    )


@activity_bp.route("/activities/<int:activity_id>", methods=["GET"])
def activity_detail(activity_id: int):
    return _render_activity_detail(activity_id)


def _render_activity_detail(activity_id: int, activity_form=None, status_code=200):
    viewer_id = session.get("user_id")

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT a.activity_id,
                       a.organizer_id,
                       a.destination_id,
                       a.title,
                       a.description,
                       a.start_time,
                       a.end_time,
                       a.meeting_point,
                       a.estimated_cost,
                       a.max_participants,
                       a.status,
                       a.created_at,
                       d.name   AS city,
                       d.region AS region,
                       c.name   AS country_name,
                       u.first_name || ' ' || u.last_name AS organizer_name,
                       u.travel_style                     AS organizer_travel_style,
                       COALESCE(pc.joined_count, 0)       AS joined_count,
                       COALESCE(pend.pending_count, 0)    AS pending_count,
                       my_ap.status                       AS my_status
                FROM Activity a
                JOIN Destination d ON d.destination_id = a.destination_id
                JOIN Country c     ON c.country_id = d.country_id
                JOIN "User" u      ON u.user_id = a.organizer_id
                LEFT JOIN (
                    SELECT activity_id, COUNT(*) AS joined_count
                    FROM ActivityParticipant
                    WHERE status = 'joined'
                    GROUP BY activity_id
                ) pc ON pc.activity_id = a.activity_id
                LEFT JOIN (
                    SELECT activity_id, COUNT(*) AS pending_count
                    FROM ActivityParticipant
                    WHERE status = 'pending'
                    GROUP BY activity_id
                ) pend ON pend.activity_id = a.activity_id
                LEFT JOIN ActivityParticipant my_ap
                       ON my_ap.activity_id = a.activity_id
                      AND my_ap.user_id = %(viewer_id)s
                WHERE a.activity_id = %(activity_id)s;
                """,
                {"activity_id": activity_id, "viewer_id": viewer_id},
            )
            activity = cur.fetchone()
            if activity is None:
                abort(404)

            cur.execute(
                """
                SELECT u.user_id,
                       u.first_name || ' ' || u.last_name AS full_name,
                       u.travel_style,
                       ap.joined_at,
                       (u.user_id = %(organizer_id)s)     AS is_organizer
                FROM ActivityParticipant ap
                JOIN "User" u ON u.user_id = ap.user_id
                WHERE ap.activity_id = %(activity_id)s
                  AND ap.status = 'joined'
                ORDER BY (u.user_id = %(organizer_id)s) DESC, ap.joined_at ASC;
                """,
                {
                    "activity_id": activity_id,
                    "organizer_id": activity["organizer_id"],
                },
            )
            participants = cur.fetchall()

            is_organizer = viewer_id is not None and viewer_id == activity["organizer_id"]
            pending_requests = []
            if is_organizer:
                cur.execute(
                    """
                    SELECT u.user_id,
                           u.first_name || ' ' || u.last_name AS full_name,
                           u.travel_style,
                           ap.joined_at AS requested_at
                    FROM ActivityParticipant ap
                    JOIN "User" u ON u.user_id = ap.user_id
                    WHERE ap.activity_id = %s
                      AND ap.status = 'pending'
                    ORDER BY ap.joined_at ASC;
                    """,
                    (activity_id,),
                )
                pending_requests = cur.fetchall()
    except psycopg.Error as exc:
        flash(f"Database error: {exc.diag.message_primary or exc}", "error")
        return redirect(url_for("activity.list_activities"))
    finally:
        conn.close()

    return render_template(
        "activity_detail.html",
        activity=activity,
        participants=participants,
        pending_requests=pending_requests,
        viewer_id=viewer_id,
        is_organizer=is_organizer,
        activity_form=activity_form,
    ), status_code


@activity_bp.route("/activities", methods=["POST"])
@login_required
def create_activity():
    organizer_id = session["user_id"]

    destination_id_raw = request.form.get("destination_id", "").strip()
    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip() or None
    start_raw = request.form.get("start_time", "").strip()
    end_raw = request.form.get("end_time", "").strip()
    meeting_point = request.form.get("meeting_point", "").strip() or None
    cost_raw = request.form.get("estimated_cost", "").strip()
    max_part_raw = request.form.get("max_participants", "").strip()

    if not all([destination_id_raw, title, start_raw, max_part_raw]):
        flash(
            "Destination, title, start time, and max participants are required.",
            "error",
        )
        return _show_form_again("new")

    if len(title) > 100:
        flash("Title can be at most 100 characters.", "error")
        return _show_form_again("new")

    if meeting_point and len(meeting_point) > 255:
        flash("Meeting point can be at most 255 characters.", "error")
        return _show_form_again("new")

    try:
        destination_id = int(destination_id_raw)
        max_participants = int(max_part_raw)
    except ValueError:
        flash("Invalid destination or max participants value.", "error")
        return _show_form_again("new")

    if max_participants < 2:
        flash("Max participants must be at least 2.", "error")
        return _show_form_again("new")

    start_time = _parse_datetime(start_raw)
    if start_time is None:
        flash("Please enter a valid start time.", "error")
        return _show_form_again("new")

    end_time = None
    if end_raw:
        end_time = _parse_datetime(end_raw)
        if end_time is None:
            flash("Please enter a valid end time.", "error")
            return _show_form_again("new")
        if end_time <= start_time:
            flash("End time must be after start time.", "error")
            return _show_form_again("new")

    estimated_cost, cost_err = _parse_cost(cost_raw)
    if cost_err:
        flash(cost_err, "error")
        return _show_form_again("new")

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            # Verify organizer has a Trip at this destination covering the activity date
            cur.execute(
                """
                SELECT 1
                FROM Trip
                WHERE user_id = %s
                  AND destination_id = %s
                  AND start_date <= %s::date
                  AND end_date   >= %s::date
                LIMIT 1;
                """,
                (organizer_id, destination_id, start_time, start_time),
            )
            if cur.fetchone() is None:
                conn.rollback()
                flash(
                    "You can only create an activity at a destination and date covered by one of your trips.",
                    "error",
                )
                return _show_form_again("new")

            cur.execute(
                """
                INSERT INTO Activity (
                    organizer_id, destination_id, title, description,
                    start_time, end_time, meeting_point, estimated_cost, max_participants
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING activity_id;
                """,
                (
                    organizer_id,
                    destination_id,
                    title,
                    description,
                    start_time,
                    end_time,
                    meeting_point,
                    estimated_cost,
                    max_participants,
                ),
            )
            new_activity_id = cur.fetchone()["activity_id"]

            # Automatically register the organizer as a joined participant
            cur.execute(
                """
                INSERT INTO ActivityParticipant (user_id, activity_id, status)
                VALUES (%s, %s, 'joined');
                """,
                (organizer_id, new_activity_id),
            )
        conn.commit()
        flash("Shared activity created!", "success")
    except psycopg.Error as exc:
        conn.rollback()
        flash(f"Database error: {exc.diag.message_primary or exc}", "error")
        return _show_form_again("new")
    finally:
        conn.close()

    return redirect(url_for("activity.list_activities"))


@activity_bp.route("/activities/<int:activity_id>/update", methods=["POST"])
@login_required
def update_activity(activity_id: int):
    organizer_id = session["user_id"]

    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip() or None
    meeting_point = request.form.get("meeting_point", "").strip() or None
    cost_raw = request.form.get("estimated_cost", "").strip()
    max_part_raw = request.form.get("max_participants", "").strip()
    status = request.form.get("status", "active").strip()

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT organizer_id, destination_id, start_time, end_time
                FROM Activity
                WHERE activity_id = %s;
                """,
                (activity_id,),
            )
            activity = cur.fetchone()
            if activity is None:
                abort(404)
            if activity["organizer_id"] != organizer_id:
                abort(403)

            if not title or len(title) > 100:
                flash("Title is required (max 100 characters).", "error")
                return _show_form_again(activity_id)

            if meeting_point and len(meeting_point) > 255:
                flash("Meeting point can be at most 255 characters.", "error")
                return _show_form_again(activity_id)

            if status not in ALLOWED_ACTIVITY_STATUSES:
                flash("Invalid activity status.", "error")
                return _show_form_again(activity_id)

            try:
                max_participants = int(max_part_raw)
            except ValueError:
                flash("Invalid max participants value.", "error")
                return _show_form_again(activity_id)

            if max_participants < 2:
                flash("Max participants must be at least 2.", "error")
                return _show_form_again(activity_id)

            estimated_cost, cost_err = _parse_cost(cost_raw)
            if cost_err:
                flash(cost_err, "error")
                return _show_form_again(activity_id)

            if "start_time" in request.form:
                start_time = _parse_datetime(request.form.get("start_time", "").strip())
                if start_time is None:
                    flash("Please enter a valid start time.", "error")
                    return _show_form_again(activity_id)
            else:
                start_time = activity["start_time"]

            if "end_time" in request.form:
                end_raw = request.form.get("end_time", "").strip()
                if end_raw:
                    end_time = _parse_datetime(end_raw)
                    if end_time is None:
                        flash("Please enter a valid end time.", "error")
                        return _show_form_again(activity_id)
                else:
                    end_time = None
            else:
                end_time = activity["end_time"]

            if end_time is not None and end_time <= start_time:
                flash("End time must be after start time.", "error")
                return _show_form_again(activity_id)

            cur.execute(
                """
                SELECT 1
                FROM Trip
                WHERE user_id = %s
                  AND destination_id = %s
                  AND start_date <= %s::date
                  AND end_date   >= %s::date
                LIMIT 1;
                """,
                (organizer_id, activity["destination_id"], start_time, start_time),
            )
            if cur.fetchone() is None:
                flash(
                    "You can only schedule an activity on a date covered by one of your trips to this destination.",
                    "error",
                )
                return _show_form_again(activity_id)

            cur.execute(
                """
                SELECT COUNT(*) AS joined_count
                FROM ActivityParticipant
                WHERE activity_id = %s AND status = 'joined';
                """,
                (activity_id,),
            )
            joined_count = cur.fetchone()["joined_count"]
            if max_participants < joined_count:
                conn.rollback()
                flash(
                    f"Max participants cannot be less than current joined count ({joined_count}).",
                    "error",
                )
                return _show_form_again(activity_id)

            cur.execute(
                """
                UPDATE Activity
                SET title = %s,
                    description = %s,
                    start_time = %s,
                    end_time = %s,
                    meeting_point = %s,
                    estimated_cost = %s,
                    max_participants = %s,
                    status = %s
                WHERE activity_id = %s
                  AND organizer_id = %s;
                """,
                (
                    title,
                    description,
                    start_time,
                    end_time,
                    meeting_point,
                    estimated_cost,
                    max_participants,
                    status,
                    activity_id,
                    organizer_id,
                ),
            )
        conn.commit()
    except psycopg.Error as exc:
        conn.rollback()
        flash(f"Database error: {exc.diag.message_primary or exc}", "error")
        return _show_form_again(activity_id)
    finally:
        conn.close()

    flash("Activity updated.", "success")
    return _redirect_after_action(activity_id)


@activity_bp.route("/activities/<int:activity_id>/cancel", methods=["POST"])
@login_required
def cancel_activity(activity_id: int):
    organizer_id = session["user_id"]

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT organizer_id FROM Activity WHERE activity_id = %s;",
                (activity_id,),
            )
            activity = cur.fetchone()
            if activity is None:
                abort(404)
            if activity["organizer_id"] != organizer_id:
                abort(403)

            cur.execute(
                """
                UPDATE Activity
                SET status = 'cancelled'
                WHERE activity_id = %s
                  AND organizer_id = %s;
                """,
                (activity_id, organizer_id),
            )
        conn.commit()
    except psycopg.Error as exc:
        conn.rollback()
        flash(f"Database error: {exc.diag.message_primary or exc}", "error")
        return _redirect_after_action(activity_id)
    finally:
        conn.close()

    flash("Activity cancelled.", "success")
    return _redirect_after_action(activity_id)


@activity_bp.route("/activities/<int:activity_id>/delete", methods=["POST"])
@login_required
def delete_activity(activity_id: int):
    organizer_id = session["user_id"]

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT organizer_id FROM Activity WHERE activity_id = %s;",
                (activity_id,),
            )
            activity = cur.fetchone()
            if activity is None:
                abort(404)
            if activity["organizer_id"] != organizer_id:
                abort(403)

            cur.execute(
                "DELETE FROM Activity WHERE activity_id = %s AND organizer_id = %s;",
                (activity_id, organizer_id),
            )
        conn.commit()
    except psycopg.Error as exc:
        conn.rollback()
        flash(f"Database error: {exc.diag.message_primary or exc}", "error")
        return redirect(url_for("activity.list_activities"))
    finally:
        conn.close()

    flash("Activity deleted.", "success")
    return redirect(url_for("activity.list_activities"))


@activity_bp.route("/activities/<int:activity_id>/join", methods=["POST"])
@login_required
def join_activity(activity_id: int):
    user_id = session["user_id"]

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT activity_id, organizer_id, max_participants, status
                FROM Activity
                WHERE activity_id = %s
                FOR UPDATE;
                """,
                (activity_id,),
            )
            activity = cur.fetchone()
            if activity is None:
                conn.rollback()
                flash("Activity not found.", "error")
                return redirect(url_for("activity.list_activities"))

            if activity["status"] != "active":
                conn.rollback()
                flash("You can only request to join active activities.", "error")
                return _redirect_after_action(activity_id)

            if activity["organizer_id"] == user_id:
                conn.rollback()
                flash("You are the organizer of this activity.", "error")
                return _redirect_after_action(activity_id)

            cur.execute(
                """
                SELECT status
                FROM ActivityParticipant
                WHERE user_id = %s AND activity_id = %s;
                """,
                (user_id, activity_id),
            )
            existing = cur.fetchone()
            if existing is not None and existing["status"] == "joined":
                conn.rollback()
                flash("You have already joined this activity.", "error")
                return _redirect_after_action(activity_id)
            if existing is not None and existing["status"] == "pending":
                conn.rollback()
                flash("You already have a pending join request for this activity.", "error")
                return _redirect_after_action(activity_id)

            # Capacity check: COUNT(status='joined') < max_participants
            cur.execute(
                """
                SELECT COUNT(*) AS joined_count
                FROM ActivityParticipant
                WHERE activity_id = %s AND status = 'joined';
                """,
                (activity_id,),
            )
            joined_count = cur.fetchone()["joined_count"]
            if joined_count >= activity["max_participants"]:
                conn.rollback()
                flash(
                    "This activity has reached its maximum participant capacity.",
                    "error",
                )
                return _redirect_after_action(activity_id)

            cur.execute(
                """
                INSERT INTO ActivityParticipant (user_id, activity_id, status, joined_at)
                VALUES (%s, %s, 'pending', CURRENT_TIMESTAMP)
                ON CONFLICT (user_id, activity_id)
                DO UPDATE SET status = 'pending', joined_at = CURRENT_TIMESTAMP;
                """,
                (user_id, activity_id),
            )
        conn.commit()
        flash("Join request sent to the organizer.", "success")
    except psycopg.Error as exc:
        conn.rollback()
        flash(f"Database error: {exc.diag.message_primary or exc}", "error")
    finally:
        conn.close()

    return _redirect_after_action(activity_id)


@activity_bp.route(
    "/activities/<int:activity_id>/requests/<int:requester_id>/<action>",
    methods=["POST"],
)
@login_required
def respond_activity_request(activity_id: int, requester_id: int, action: str):
    organizer_id = session["user_id"]
    if action not in ("accept", "reject"):
        abort(404)

    next_page = request.form.get("next", "").strip()
    if next_page == "detail":
        redirect_url = url_for("activity.activity_detail", activity_id=activity_id)
    elif next_page == "activities":
        redirect_url = url_for("activity.list_activities")
    else:
        redirect_url = url_for("notifications.index")

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT activity_id, organizer_id, max_participants, status
                FROM Activity
                WHERE activity_id = %s
                FOR UPDATE;
                """,
                (activity_id,),
            )
            activity = cur.fetchone()
            if activity is None:
                abort(404)
            if activity["organizer_id"] != organizer_id:
                abort(403)

            cur.execute(
                """
                SELECT status
                FROM ActivityParticipant
                WHERE activity_id = %s AND user_id = %s;
                """,
                (activity_id, requester_id),
            )
            req_row = cur.fetchone()
            if req_row is None or req_row["status"] != "pending":
                conn.rollback()
                flash(
                    "This join request does not exist or was already handled.", "error"
                )
                return redirect(redirect_url)

            if action == "accept":
                if activity["status"] != "active":
                    conn.rollback()
                    flash(
                        "You can only accept requests for active activities.", "error"
                    )
                    return redirect(redirect_url)

                cur.execute(
                    """
                    SELECT COUNT(*) AS joined_count
                    FROM ActivityParticipant
                    WHERE activity_id = %s AND status = 'joined';
                    """,
                    (activity_id,),
                )
                joined_count = cur.fetchone()["joined_count"]
                if joined_count >= activity["max_participants"]:
                    conn.rollback()
                    flash(
                        "Cannot accept request: this activity has reached its maximum participant capacity.",
                        "error",
                    )
                    return redirect(redirect_url)

                cur.execute(
                    """
                    UPDATE ActivityParticipant
                    SET status = 'joined', joined_at = CURRENT_TIMESTAMP
                    WHERE activity_id = %s
                      AND user_id = %s
                      AND status = 'pending';
                    """,
                    (activity_id, requester_id),
                )
                conn.commit()
                flash("Join request accepted.", "success")
            else:
                cur.execute(
                    """
                    UPDATE ActivityParticipant
                    SET status = 'rejected', joined_at = CURRENT_TIMESTAMP
                    WHERE activity_id = %s
                      AND user_id = %s
                      AND status = 'pending';
                    """,
                    (activity_id, requester_id),
                )
                conn.commit()
                flash("Join request rejected.", "success")
    except psycopg.Error as exc:
        conn.rollback()
        flash(f"Database error: {exc.diag.message_primary or exc}", "error")
    finally:
        conn.close()

    return redirect(redirect_url)


@activity_bp.route("/activities/<int:activity_id>/leave", methods=["POST"])
@login_required
def leave_activity(activity_id: int):
    user_id = session["user_id"]

    conn = get_db_connection()
    prev_status = None
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT organizer_id FROM Activity WHERE activity_id = %s;",
                (activity_id,),
            )
            activity = cur.fetchone()
            if activity is None:
                abort(404)
            if activity["organizer_id"] == user_id:
                flash(
                    "Organizers cannot leave their own activity; cancel or delete it instead.",
                    "error",
                )
                return _redirect_after_action(activity_id)

            cur.execute(
                """
                SELECT status
                FROM ActivityParticipant
                WHERE activity_id = %s AND user_id = %s;
                """,
                (activity_id, user_id),
            )
            existing = cur.fetchone()
            prev_status = existing["status"] if existing else None

            cur.execute(
                """
                UPDATE ActivityParticipant
                SET status = 'left'
                WHERE activity_id = %s
                  AND user_id = %s
                  AND status IN ('joined', 'pending');
                """,
                (activity_id, user_id),
            )
            updated = cur.rowcount
        conn.commit()
    except psycopg.Error as exc:
        conn.rollback()
        flash(f"Database error: {exc.diag.message_primary or exc}", "error")
        return _redirect_after_action(activity_id)
    finally:
        conn.close()

    if updated and prev_status == "pending":
        flash("Join request cancelled.", "success")
    elif updated:
        flash("You left the activity.", "success")
    else:
        flash(
            "You are not currently a participant or requester in this activity.",
            "error",
        )

    return _redirect_after_action(activity_id)
