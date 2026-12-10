from flask import Blueprint, abort, render_template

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
