# Trip group chat Owner: Mert Yaşar
# The group of a trip is the trip owner plus every user whose trip has an accepted
# match with this trip. Only group members can read or write the group chat.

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

group_chat_blueprint = Blueprint("group_chat", __name__)
MAX_MESSAGE_LENGTH = 2000
MIN_GROUP_SIZE = 3   # with only 2 people the private chat of the match is used


def get_group_members(cur, trip_id):
    """Members of a trip's group: the trip owner first, then everyone whose trip
    has an accepted match with this trip (either direction)."""

    cur.execute(
        """
        WITH member_ids AS (
            -- 1) the owner of the trip
            SELECT user_id
            FROM Trip
            WHERE trip_id = %(trip)s
            UNION
            -- 2) this trip sent the request and the other trip accepted it
            SELECT other.user_id
            FROM Match m
            JOIN Trip other ON other.trip_id = m.target_trip_id
            WHERE m.requester_trip_id = %(trip)s AND m.status = 'accepted'
            UNION
            -- 3) the other trip sent the request and this trip accepted it
            SELECT other.user_id
            FROM Match m
            JOIN Trip other ON other.trip_id = m.requester_trip_id
            WHERE m.target_trip_id = %(trip)s AND m.status = 'accepted'
        )
        SELECT u.user_id,
               u.first_name || ' ' || u.last_name AS name,
               (u.user_id = (SELECT user_id FROM Trip WHERE trip_id = %(trip)s)) AS is_owner
        FROM member_ids mi
        JOIN "User" u ON u.user_id = mi.user_id
        ORDER BY is_owner DESC, name;
        """,
        {"trip": trip_id},
    )
    return cur.fetchall()

def is_group_chat_open(cur, trip_id, members):
    """The chat opens when the group has 3+ travelers. Once someone has written in it,
    it stays open even if the group gets smaller, so nobody loses the history."""
    if len(members) >= MIN_GROUP_SIZE:
        return True
    cur.execute(
        "SELECT EXISTS (SELECT 1 FROM TripMessage WHERE trip_id = %s) AS has_messages;",
        (trip_id,),
    )
    return cur.fetchone()["has_messages"]


def load_group(cur, trip_id):

    """Returns the trip and its group members; aborts 404 if the trip does not exist."""
    cur.execute(
        """
        SELECT t.trip_id, t.user_id AS owner_id, t.start_date, t.end_date,
               d.name AS city, c.name AS country
        FROM Trip t
        JOIN Destination d ON d.destination_id = t.destination_id
        JOIN Country c     ON c.country_id = d.country_id
        WHERE t.trip_id = %s;
        """,
        (trip_id,),
    )
    trip = cur.fetchone()
    if trip is None:
        abort(404)
    return trip, get_group_members(cur, trip_id)


def is_member(members, user_id):

    return any(m["user_id"] == user_id for m in members)


@group_chat_blueprint.route("/trips/<int:trip_id>/group", methods=["GET"])
@login_required
def show(trip_id):

    user_id = session["user_id"]

    connection = get_db_connection()

    try:
        with connection.cursor() as cur:
            trip, members = load_group(cur, trip_id)
            if not is_member(members, user_id):
                abort(403)

            if not is_group_chat_open(cur, trip_id, members):
                flash("The group chat opens when at least 3 travelers are in the group. "
                      "Use the private chat in Messages instead.", "error")
                return redirect(url_for("messages.inbox"))            

            cur.execute(
                """
                SELECT tm.trip_message_id, tm.sender_id, tm.content, tm.sent_at,
                       u.first_name || ' ' || u.last_name AS sender_name
                FROM TripMessage tm
                JOIN "User" u ON u.user_id = tm.sender_id
                WHERE tm.trip_id = %s
                ORDER BY tm.sent_at, tm.trip_message_id;
                """,
                (trip_id,),
            )
            chat = cur.fetchall()            

    finally:
        connection.close()

    return render_template("group_chat.html", trip=trip, members=members, chat=chat, max_length= MAX_MESSAGE_LENGTH)


@group_chat_blueprint.route("/trips/<int:trip_id>/group", methods=["POST"])
@login_required
def send(trip_id):

    user_id = session["user_id"]
    content = request.form.get("content", "").strip()

    connection = get_db_connection()
    try:
        with connection.cursor() as cur:
            trip, members = load_group(cur, trip_id)
            if not is_member(members, user_id):
                abort(403)

            if not is_group_chat_open(cur, trip_id, members):
                flash("The group chat opens when at least 3 travelers are in the group. "
                      "Use the private chat in Messages instead.", "error")
                return redirect(url_for("messages.inbox"))


            if not content:
                flash("Message can not be empty.", "error")
                return redirect(url_for("group_chat.show", trip_id=trip_id))

            if len(content) > MAX_MESSAGE_LENGTH:
                flash("Message limit exceeded.", "error")
                return redirect(url_for("group_chat.show", trip_id=trip_id))

            cur.execute(
                """
                INSERT INTO TripMessage (trip_id, sender_id, content)
                VALUES (%s, %s, %s);
                """,
                (trip_id, user_id, content),
            )

        connection.commit()
    except psycopg.Error as exc:
        connection.rollback()
        flash(f"Database error: {exc.diag.message_primary}", "error")
    finally:
        connection.close()

    return redirect(url_for("group_chat.show", trip_id=trip_id) + '#bottom')


@group_chat_blueprint.route(
    "/trips/<int:trip_id>/group/<int:message_id>/unsend", methods=["POST"]
)
@login_required
def unsend(trip_id, message_id):
    user_id = session["user_id"]

    connection = get_db_connection()
    try:
        with connection.cursor() as cur:
            trip, members = load_group(cur, trip_id)
            if not is_member(members, user_id):
                abort(403)

            # sender_id in the WHERE: nobody can delete a message of someone else
            cur.execute(
                """
                DELETE FROM TripMessage
                WHERE trip_message_id = %s
                  AND trip_id = %s
                  AND sender_id = %s;
                """,
                (message_id, trip_id, user_id),
            )
            deleted = cur.rowcount > 0
        connection.commit()

    except psycopg.Error as exc:
        connection.rollback()
        flash(f"Database error: {exc.diag.message_primary}", "error")
        return redirect(url_for("group_chat.show", trip_id=trip_id))
    finally:
        connection.close()

    if deleted:
        flash("Message unsent.", "success")
    else:
        flash("You can only unsend your own messages.", "error")
    return redirect(url_for("group_chat.show", trip_id=trip_id) + "#bottom")
