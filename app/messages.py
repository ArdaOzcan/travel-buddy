# Messaging pages (FR-06)   Owner: Sungur Kayra İşler
# Travellers can chat only inside an ACCEPTED match, and only the two trip owners of that
# match can read or write its messages.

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
from .group_chat import MIN_GROUP_SIZE

messages_bp = Blueprint("messages", __name__)

MAX_MESSAGE_LENGTH = 2000


@messages_bp.app_context_processor
def inject_unread_count():
    """Makes `unread_count` available in every template (for the nav link)."""
    user_id = session.get("user_id")
    if user_id is None:
        return {"unread_count": 0}

    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT COUNT(*) AS n
                FROM Message msg
                JOIN Match m ON m.match_id = msg.match_id
                JOIN Trip t1 ON t1.trip_id = m.requester_trip_id
                JOIN Trip t2 ON t2.trip_id = m.target_trip_id
                WHERE m.status = 'accepted'
                  AND %(uid)s IN (t1.user_id, t2.user_id)
                  AND msg.is_read = FALSE
                  AND msg.sender_id IS DISTINCT FROM %(uid)s;
                """,
                {"uid": user_id},
            )
            return {"unread_count": cur.fetchone()["n"]}
    except psycopg.Error:
        return {"unread_count": 0}  # a counter must never break the page
    finally:
        if conn is not None:
            conn.close()


@messages_bp.route("/messages", methods=["GET"])
@login_required
def inbox():
    user_id = session["user_id"]

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            # One row per accepted match of the user: the other traveller, the city,
            # the last message and the number of unread messages.
            cur.execute(
                """
                WITH my_matches AS (
                    SELECT m.match_id,
                           m.responded_at,
                           t2.destination_id,
                           CASE WHEN t1.user_id = %(uid)s THEN t2.user_id
                                ELSE t1.user_id
                           END AS other_user_id
                    FROM Match m
                    JOIN Trip t1 ON t1.trip_id = m.requester_trip_id
                    JOIN Trip t2 ON t2.trip_id = m.target_trip_id
                    WHERE m.status = 'accepted'
                      AND %(uid)s IN (t1.user_id, t2.user_id)
                )
                SELECT mm.match_id,
                       u.user_id AS other_user_id,
                       u.first_name || ' ' || u.last_name AS other_name,
                       d.name  AS city,
                       c.name  AS country,
                       last_msg.content   AS last_content,
                       last_msg.sent_at   AS last_sent_at,
                       (last_msg.sender_id = %(uid)s) AS last_is_mine,
                       COALESCE(unread.n, 0) AS unread
                FROM my_matches mm
                JOIN "User" u      ON u.user_id = mm.other_user_id
                JOIN Destination d ON d.destination_id = mm.destination_id
                JOIN Country c     ON c.country_id = d.country_id
                LEFT JOIN LATERAL (
                    SELECT content, sent_at, sender_id
                    FROM Message
                    WHERE match_id = mm.match_id
                    ORDER BY sent_at DESC, message_id DESC
                    LIMIT 1
                ) last_msg ON TRUE
                LEFT JOIN LATERAL (
                    SELECT COUNT(*) AS n
                    FROM Message
                    WHERE match_id = mm.match_id
                      AND is_read = FALSE
                      AND sender_id IS DISTINCT FROM %(uid)s
                ) unread ON TRUE
                ORDER BY COALESCE(last_msg.sent_at, mm.responded_at) DESC NULLS LAST;
                """,
                {"uid": user_id},
            )
            chats = cur.fetchall()

            # Group chats: trips I own or am matched with, that have 3+ travelers.
            cur.execute(
                """
                WITH my_groups AS (
                    SELECT trip_id                     -- trips I own
                    FROM Trip
                    WHERE user_id = %(uid)s
                    UNION
                    SELECT CASE WHEN mine.trip_id = m.requester_trip_id
                                THEN m.target_trip_id
                                ELSE m.requester_trip_id
                           END                          -- trips one of my trips is matched with
                    FROM Match m
                    JOIN Trip mine ON mine.trip_id IN (m.requester_trip_id, m.target_trip_id)
                    WHERE m.status = 'accepted'
                      AND mine.user_id = %(uid)s
                )
                SELECT g.trip_id,
                       d.name AS city,
                       c.name AS country,
                       t.start_date, t.end_date,
                       owner.first_name || ' ' || owner.last_name AS organizer_name,
                       size.members,
                       last_msg.content AS last_content,
                       last_msg.sent_at AS last_sent_at,
                       (last_msg.sender_id = %(uid)s) AS last_is_mine
                FROM my_groups g
                JOIN Trip t        ON t.trip_id = g.trip_id
                JOIN "User" owner  ON owner.user_id = t.user_id
                JOIN Destination d ON d.destination_id = t.destination_id
                JOIN Country c     ON c.country_id = d.country_id
                CROSS JOIN LATERAL (
                    SELECT 1 + COUNT(DISTINCT other.user_id) AS members
                    FROM Match m
                    JOIN Trip other
                      ON other.trip_id = CASE WHEN m.requester_trip_id = g.trip_id
                                              THEN m.target_trip_id
                                              ELSE m.requester_trip_id
                                         END
                    WHERE m.status = 'accepted'
                      AND g.trip_id IN (m.requester_trip_id, m.target_trip_id)
                      AND other.user_id <> t.user_id
                ) size
                LEFT JOIN LATERAL (
                    SELECT content, sent_at, sender_id
                    FROM TripMessage
                    WHERE trip_id = g.trip_id
                    ORDER BY sent_at DESC, trip_message_id DESC
                    LIMIT 1
                ) last_msg ON TRUE
                WHERE size.members >= %(min_size)s      -- 3+ travelers
                   OR last_msg.sent_at IS NOT NULL      -- or the chat was already started 
                ORDER BY last_msg.sent_at DESC NULLS LAST, t.start_date;
                """,
                {"uid": user_id, "min_size": MIN_GROUP_SIZE},
            )
            groups = cur.fetchall()

    finally:
        conn.close()

    return render_template("messages.html", chats=chats, groups=groups)


def _load_match_for_user(cur, match_id, user_id):
    """Returns the match header; aborts 404 if missing or 403 if not a participant."""
    cur.execute(
        """
        SELECT m.match_id, m.status,
               t1.user_id AS user_a, t2.user_id AS user_b,
               d.name AS city, c.name AS country,
               t1.start_date AS a_start, t1.end_date AS a_end,
               t2.start_date AS b_start, t2.end_date AS b_end
        FROM Match m
        JOIN Trip t1       ON t1.trip_id = m.requester_trip_id
        JOIN Trip t2       ON t2.trip_id = m.target_trip_id
        JOIN Destination d ON d.destination_id = t2.destination_id
        JOIN Country c     ON c.country_id = d.country_id
        WHERE m.match_id = %s;
        """,
        (match_id,),
    )
    match = cur.fetchone()
    if match is None:
        abort(404)
    if user_id not in (match["user_a"], match["user_b"]):
        abort(403)
    return match


@messages_bp.route("/matches/<int:match_id>/messages", methods=["GET"])
@login_required
def conversation(match_id):
    user_id = session["user_id"]

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            match = _load_match_for_user(cur, match_id, user_id)
            if match["status"] != "accepted":
                flash("The chat opens after the match request is accepted.", "error")
                return redirect(url_for("messages.inbox"))

            other_id = (
                match["user_b"] if match["user_a"] == user_id else match["user_a"]
            )
            cur.execute(
                "SELECT user_id, first_name || ' ' || last_name AS name FROM \"User\" WHERE user_id = %s;",
                (other_id,),
            )
            other = cur.fetchone()

            # Opening the chat marks the messages I received as read.
            cur.execute(
                """
                UPDATE Message
                SET is_read = TRUE
                WHERE match_id = %s
                  AND is_read = FALSE
                  AND sender_id IS DISTINCT FROM %s;
                """,
                (match_id, user_id),
            )

            # LEFT JOIN: a message whose sender no longer exists is still shown.
            cur.execute(
                """
                SELECT msg.message_id,
                       msg.sender_id,
                       COALESCE(u.first_name || ' ' || u.last_name, 'Deleted user') AS sender_name,
                       msg.content,
                       msg.sent_at,
                       msg.is_read
                FROM Message msg
                LEFT JOIN "User" u ON u.user_id = msg.sender_id
                WHERE msg.match_id = %s
                ORDER BY msg.sent_at, msg.message_id;
                """,
                (match_id,),
            )
            chat = cur.fetchall()
        conn.commit()
    except psycopg.Error:
        conn.rollback()
        abort(500)
    finally:
        conn.close()

    return render_template(
        "conversation.html",
        match=match,
        other=other,
        chat=chat,
        max_length=MAX_MESSAGE_LENGTH,
    )


@messages_bp.route("/matches/<int:match_id>/messages", methods=["POST"])
@login_required
def send_message(match_id):
    user_id = session["user_id"]
    content = request.form.get("content", "").strip()

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            match = _load_match_for_user(cur, match_id, user_id)
            if match["status"] != "accepted":
                flash(
                    "You can only send messages in your own accepted matches.", "error"
                )
                return redirect(url_for("messages.inbox"))

            if not content:
                flash("Message cannot be empty.", "error")
                return redirect(url_for("messages.conversation", match_id=match_id))
            if len(content) > MAX_MESSAGE_LENGTH:
                flash(
                    f"Message can be at most {MAX_MESSAGE_LENGTH} characters.", "error"
                )
                return redirect(url_for("messages.conversation", match_id=match_id))

            cur.execute(
                """
                INSERT INTO Message (match_id, sender_id, content)
                VALUES (%s, %s, %s);
                """,
                (match_id, user_id, content),
            )
        conn.commit()
    except psycopg.Error as exc:
        conn.rollback()
        flash(f"Database error: {exc.diag.message_primary or exc}", "error")
        return redirect(url_for("messages.conversation", match_id=match_id))
    finally:
        conn.close()

    return redirect(url_for("messages.conversation", match_id=match_id) + "#bottom")


@messages_bp.route(
    "/matches/<int:match_id>/messages/<int:message_id>/unsend", methods=["POST"]
)
@login_required
def unsend_message(match_id, message_id):
    user_id = session["user_id"]

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            _load_match_for_user(cur, match_id, user_id)
            cur.execute(
                """
                SELECT sender_id
                FROM Message
                WHERE message_id = %s AND match_id = %s;
                """,
                (message_id, match_id),
            )
            msg = cur.fetchone()
            if msg is None:
                abort(404)
            if msg["sender_id"] != user_id:
                abort(403)

            cur.execute(
                """
                DELETE FROM Message
                WHERE message_id = %s
                  AND match_id = %s
                  AND sender_id = %s;
                """,
                (message_id, match_id, user_id),
            )
        conn.commit()
    except psycopg.Error as exc:
        conn.rollback()
        flash(f"Database error: {exc.diag.message_primary or exc}", "error")
        return redirect(url_for("messages.conversation", match_id=match_id))
    finally:
        conn.close()

    flash("Message unsent.", "success")
    return redirect(url_for("messages.conversation", match_id=match_id) + "#bottom")


def _load_own_message(cur, match_id, message_id, user_id):
    """Returns the message if it is in this chat and was sent by the user (404 / 403 otherwise)."""
    _load_match_for_user(cur, match_id, user_id)
    cur.execute(
        """
        SELECT message_id, sender_id, content, sent_at
        FROM Message
        WHERE message_id = %s AND match_id = %s;
        """,
        (message_id, match_id),
    )
    msg = cur.fetchone()
    if msg is None:
        abort(404)
    if msg["sender_id"] != user_id:
        abort(403)
    return msg


@messages_bp.route(
    "/matches/<int:match_id>/messages/<int:message_id>/edit", methods=["POST"]
)
@login_required
def edit_message(match_id, message_id):
    """Saves the inline edit form from the chat page (only the sender can edit)."""
    user_id = session["user_id"]
    back = url_for("messages.conversation", match_id=match_id) + f"#m{message_id}"

    content = request.form.get("content", "").strip()
    if not content:
        flash("Message cannot be empty. Use Unsend to remove it.", "error")
        return redirect(back)
    if len(content) > MAX_MESSAGE_LENGTH:
        flash(f"Message can be at most {MAX_MESSAGE_LENGTH} characters.", "error")
        return redirect(back)

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            msg = _load_own_message(cur, match_id, message_id, user_id)
            if content == msg["content"]:
                return redirect(back)

            # sender_id in the WHERE clause: only the author's own row can be changed.
            cur.execute(
                """
                UPDATE Message
                SET content = %s
                WHERE message_id = %s
                  AND match_id = %s
                  AND sender_id = %s;
                """,
                (content, message_id, match_id, user_id),
            )
            updated = cur.rowcount
        conn.commit()
    except psycopg.Error as exc:
        conn.rollback()
        flash(f"Database error: {exc.diag.message_primary or exc}", "error")
        return redirect(back)
    finally:
        conn.close()

    if updated:
        flash("Message edited.", "success")
    else:
        flash("The message could not be edited.", "error")
    return redirect(back)
