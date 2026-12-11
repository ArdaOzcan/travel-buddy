# Messaging pages (FR-06)   Owner: Sungur Kayra İşler
# Travellers can chat only inside an ACCEPTED match, and only the two trip owners of that
# match can read or write its messages.

import psycopg
from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for

from .db import get_db_connection

messages_bp = Blueprint("messages", __name__)

MAX_MESSAGE_LENGTH = 2000


def _require_login():
    if session.get("user_id") is None:
        flash("Please log in to see your messages.", "error")
        return redirect(url_for("auth.login"))
    return None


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
        return {"unread_count": 0}   # a counter must never break the page
    finally:
        if conn is not None:
            conn.close()


@messages_bp.route("/messages", methods=["GET"])
def inbox():
    redirect_response = _require_login()
    if redirect_response:
        return redirect_response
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
    finally:
        conn.close()

    return render_template("messages.html", chats=chats)


def _load_match_for_user(cur, match_id, user_id):
    """Returns the match header if the user is one of its two travellers, else None."""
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
    if match is None or user_id not in (match["user_a"], match["user_b"]):
        return None
    return match


@messages_bp.route("/matches/<int:match_id>/messages", methods=["GET"])
def conversation(match_id):
    redirect_response = _require_login()
    if redirect_response:
        return redirect_response
    user_id = session["user_id"]

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            match = _load_match_for_user(cur, match_id, user_id)
            if match is None:
                abort(404)
            if match["status"] != "accepted":
                flash("The chat opens after the match request is accepted.", "error")
                return redirect(url_for("messages.inbox"))

            other_id = match["user_b"] if match["user_a"] == user_id else match["user_a"]
            cur.execute(
                'SELECT user_id, first_name || \' \' || last_name AS name FROM "User" WHERE user_id = %s;',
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
        "conversation.html", match=match, other=other, chat=chat, max_length=MAX_MESSAGE_LENGTH
    )


@messages_bp.route("/matches/<int:match_id>/messages", methods=["POST"])
def send_message(match_id):
    redirect_response = _require_login()
    if redirect_response:
        return redirect_response
    user_id = session["user_id"]

    content = request.form.get("content", "").strip()
    if not content:
        flash("Message cannot be empty.", "error")
        return redirect(url_for("messages.conversation", match_id=match_id))
    if len(content) > MAX_MESSAGE_LENGTH:
        flash(f"Message can be at most {MAX_MESSAGE_LENGTH} characters.", "error")
        return redirect(url_for("messages.conversation", match_id=match_id))

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            # The row is inserted only if the match is accepted and the sender owns one
            # of its two trips. Otherwise the SELECT returns no row and nothing is inserted.
            cur.execute(
                """
                INSERT INTO Message (match_id, sender_id, content)
                SELECT m.match_id, %(uid)s, %(content)s
                FROM Match m
                JOIN Trip t1 ON t1.trip_id = m.requester_trip_id
                JOIN Trip t2 ON t2.trip_id = m.target_trip_id
                WHERE m.match_id = %(mid)s
                  AND m.status = 'accepted'
                  AND %(uid)s IN (t1.user_id, t2.user_id)
                RETURNING message_id;
                """,
                {"uid": user_id, "content": content, "mid": match_id},
            )
            inserted = cur.fetchone()
        conn.commit()
    except psycopg.Error as exc:
        conn.rollback()
        flash(f"Database error: {exc.diag.message_primary or exc}", "error")
        return redirect(url_for("messages.conversation", match_id=match_id))
    finally:
        conn.close()

    if inserted is None:
        flash("You can only send messages in your own accepted matches.", "error")
        return redirect(url_for("messages.inbox"))
    return redirect(url_for("messages.conversation", match_id=match_id) + "#bottom")


@messages_bp.route("/matches/<int:match_id>/messages/<int:message_id>/unsend", methods=["POST"])
def unsend_message(match_id, message_id):
    redirect_response = _require_login()
    if redirect_response:
        return redirect_response
    user_id = session["user_id"]

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            # Only the sender can take a message back. The extra conditions make sure the
            # message belongs to this chat, so no other row can be deleted by changing the URL.
            cur.execute(
                """
                DELETE FROM Message
                WHERE message_id = %s
                  AND match_id = %s
                  AND sender_id = %s;
                """,
                (message_id, match_id, user_id),
            )
            deleted = cur.rowcount
        conn.commit()
    except psycopg.Error as exc:
        conn.rollback()
        flash(f"Database error: {exc.diag.message_primary or exc}", "error")
        return redirect(url_for("messages.conversation", match_id=match_id))
    finally:
        conn.close()

    if deleted:
        flash("Message unsent.", "success")
    else:
        flash("You can only unsend your own messages.", "error")
    return redirect(url_for("messages.conversation", match_id=match_id) + "#bottom")
