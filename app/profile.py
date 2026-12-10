import psycopg
from flask import Blueprint, abort, render_template, flash, redirect, request, session, url_for

from .db import get_db_connection

profile_bp = Blueprint("profile", __name__)

@profile_bp.route("/users/<int:user_id>", methods=["GET"])
def profile(user_id):
    connection = get_db_connection()
    try:
        with connection.cursor() as cur:

            # 1 - user info + average rating + number of reviews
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
                (user_id,),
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
                (user_id,),
            )

            reviews = cur.fetchall()
    finally:
        connection.close()

    if user is None:
        abort(404, description="User can not be found.")

    return render_template("profile.html", user=user, reviews=reviews)


@profile_bp.route("/users/<int:user_id>/reviews", methods=["POST"])
def add_review(user_id):


    # only logged in users can add review
    reviewer_id = session.get("user_id")   # yorumu yazanın id si sessiondan geliyor, böylece kimse başkası adına yorum yazamaz
    if reviewer_id is None:
        flash("Please log in to write review.", "error")
        return redirect(url_for("auth.login"))


    #read the form
    comment = request.form.get("comment", "").strip() or None

    try:
        rating = int(request.form.get("rating", ""))
    except ValueError:
        flash("Please choose a rating.", "error")
        return redirect(url_for("profile.profile", user_id=user_id))


    connection = get_db_connection()
    try:
        with connection.cursor() as cur:

            # accepted match + end of the trip, used SELECT 1 to chekc if there is at least one record
            cur.execute(  
                """
                SELECT 1 
                FROM Match m
                JOIN Trip t1 ON t1.trip_id = m.requester_trip_id
                JOIN Trip t2 ON t2.trip_id = m.target_trip_id
                WHERE m.status = 'accepted'
                   AND ((t1.user_id = %s AND t2.user_id = %s)
                    OR (t1.user_id = %s AND t2.user_id = %s))
                   AND t1.end_date < CURRENT_DATE
                   AND t2.end_date < CURRENT_DATE
                LIMIT 1;
                """,
                (reviewer_id, user_id, user_id, reviewer_id),
            )

            if cur.fetchone() is None:
                flash("You can only review travelers you had an accepted match with, after both trips ended.", "error")
                return redirect(url_for("profile.profile", user_id=user_id))


            # insert the review
            cur.execute(
                """
                INSERT INTO Review (reviewer_id, reviewed_user_id, rating, comment)
                VALUES (%s, %s, %s, %s);
                """,
                (reviewer_id, user_id, rating, comment),
            )

        connection.commit()
    except psycopg.errors.UniqueViolation:
        connection.rollback()
        flash("You have already reviewed this traveler", "error")
        return redirect(url_for("profile.profile", user_id=user_id))
    except psycopg.Error as exc:
        connection.rollback()
        flash(f"Database error: {exc.diag.message_primary}", "error")
        return redirect(url_for("profile.profile", user_id=user_id))
    finally:
        connection.close()

    flash("Your review has been saved.", "success")
    return redirect(url_for("profile.profile", user_id=user_id))
            

