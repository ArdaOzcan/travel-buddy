from datetime import date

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
from psycopg.rows import dict_row

from .auth import login_required
from .db import get_db_connection
from .photos import (
    delete_uploaded_photo,
    is_uploaded_photo,
    read_uploaded_photo,
    save_photo,
)

profile_bp = Blueprint("profile", __name__)

GENDERS = {"female", "male", "other", "prefer_not_to_say"}
TRAVEL_STYLES = {"budget", "backpacking", "comfort", "luxury", "adventure"}


@profile_bp.route("/profilesettings", methods=["GET", "POST"])
@login_required
def profile_settings():
    user_id = session.get("user_id")
    saved_photo = None  # a new photo file written in this request (removed again if saving fails)

    connection = get_db_connection()
    try:
        with connection.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT email, first_name, last_name, birth_date, gender, bio,
                       primary_language, travel_style, profile_photo_url
                FROM "User"
                WHERE user_id = %s;
                """,
                (user_id,),
            )
            user = cur.fetchone()
            if user is None:
                abort(404, description="User can not be found.")

            cur.execute("SELECT interest_id, name FROM Interest ORDER BY name;")
            all_interests = cur.fetchall()
            valid_interest_ids = {row["interest_id"] for row in all_interests}

            cur.execute(
                "SELECT interest_id FROM UserInterest WHERE user_id = %s;",
                (user_id,),
            )
            selected_interest_ids = {row["interest_id"] for row in cur.fetchall()}

            if request.method == "GET":
                form = dict(user)
                form["birth_date"] = (
                    user["birth_date"].isoformat() if user["birth_date"] else ""
                )
                return render_template(
                    "profile_settings.html",
                    form=form,
                    genders=sorted(GENDERS),
                    travel_styles=sorted(TRAVEL_STYLES),
                    all_interests=all_interests,
                    selected_interest_ids=selected_interest_ids,
                )

            f = request.form
            form = {
                "email": f.get("email", "").strip().lower(),
                "first_name": f.get("first_name", "").strip(),
                "last_name": f.get("last_name", "").strip(),
                "birth_date": f.get("birth_date", "").strip(),
                "gender": f.get("gender", "").strip(),
                "bio": f.get("bio", "").strip(),
                "primary_language": f.get("primary_language", "").strip(),
                "travel_style": f.get("travel_style", "").strip(),
                "profile_photo_url": f.get("profile_photo_url", "").strip(),
            }

            raw_interest_ids = f.getlist("interest_ids")
            selected_interest_ids = {
                int(iid)
                for iid in raw_interest_ids
                if iid.isdigit() and int(iid) in valid_interest_ids
            }

            errors = []

            if (
                not form["email"]
                or "@" not in form["email"]
                or len(form["email"]) > 255
            ):
                errors.append("Please enter a valid email address.")
            if not form["first_name"] or len(form["first_name"]) > 50:
                errors.append("First name is required (max 50 characters).")
            if not form["last_name"] or len(form["last_name"]) > 50:
                errors.append("Last name is required (max 50 characters).")

            birth_date = None
            if form["birth_date"]:
                try:
                    birth_date = date.fromisoformat(form["birth_date"])
                    if birth_date > date.today():
                        errors.append("Birth date can not be in the future.")
                except ValueError:
                    errors.append("Birth date is not valid.")

            if form["gender"] and form["gender"] not in GENDERS:
                errors.append("Please choose a valid gender option.")
            if form["travel_style"] and form["travel_style"] not in TRAVEL_STYLES:
                errors.append("Please choose a valid travel style.")
            if len(form["bio"]) > 500:
                errors.append("Bio can be at most 500 characters.")
            if len(form["primary_language"]) > 50:
                errors.append("Primary language can be at most 50 characters.")

            # Profile photo: remove it, upload a new file, paste a link, or keep the uploaded one.
            current_photo = user["profile_photo_url"]
            form["current_photo"] = current_photo
            photo_file = request.files.get("profile_photo")
            photo_data = None
            if f.get("remove_photo") == "1":
                new_photo = None
            elif photo_file and photo_file.filename:
                photo_data, extension, photo_error = read_uploaded_photo(photo_file)
                if photo_error:
                    errors.append(photo_error)
                new_photo = current_photo  # replaced by the new file after all checks pass
            elif form["profile_photo_url"]:
                new_photo = form["profile_photo_url"]
                if len(new_photo) > 255 or not new_photo.startswith(("http://", "https://")):
                    errors.append(
                        "Photo URL must start with http:// or https:// (max 255 characters)."
                    )
            elif is_uploaded_photo(current_photo):
                new_photo = current_photo  # the link box is empty because the photo was uploaded
            else:
                new_photo = None

            if errors:
                for e in errors:
                    flash(e, "error")
                return (
                    render_template(
                        "profile_settings.html",
                        form=form,
                        genders=sorted(GENDERS),
                        travel_styles=sorted(TRAVEL_STYLES),
                        all_interests=all_interests,
                        selected_interest_ids=selected_interest_ids,
                    ),
                    400,
                )

            if photo_data is not None:
                new_photo = save_photo(photo_data, extension, user_id)
                saved_photo = new_photo

            cur.execute(
                """
                UPDATE "User"
                SET email = %s,
                    first_name = %s,
                    last_name = %s,
                    birth_date = %s,
                    gender = %s,
                    bio = %s,
                    primary_language = %s,
                    travel_style = %s,
                    profile_photo_url = %s
                WHERE user_id = %s;
                """,
                (
                    form["email"],
                    form["first_name"],
                    form["last_name"],
                    birth_date,
                    form["gender"] or None,
                    form["bio"] or None,
                    form["primary_language"] or None,
                    form["travel_style"] or None,
                    new_photo,
                    user_id,
                ),
            )

            cur.execute("DELETE FROM UserInterest WHERE user_id = %s;", (user_id,))
            if selected_interest_ids:
                cur.executemany(
                    "INSERT INTO UserInterest (user_id, interest_id) VALUES (%s, %s);",
                    [(user_id, iid) for iid in sorted(selected_interest_ids)],
                )

        connection.commit()
        session["first_name"] = form["first_name"]
        if new_photo != current_photo:
            delete_uploaded_photo(current_photo)  # the old file is not needed any more
    except psycopg.errors.UniqueViolation:
        connection.rollback()
        delete_uploaded_photo(saved_photo)
        flash("That email address is already in use.", "error")
        return (
            render_template(
                "profile_settings.html",
                form=form,
                genders=sorted(GENDERS),
                travel_styles=sorted(TRAVEL_STYLES),
                all_interests=all_interests,
                selected_interest_ids=selected_interest_ids,
            ),
            409,
        )
    except psycopg.Error as exc:
        connection.rollback()
        delete_uploaded_photo(saved_photo)
        flash(f"Database error: {exc.diag.message_primary}", "error")
        return redirect(url_for("profile.profile_settings"))
    finally:
        connection.close()

    flash("Your profile has been updated.", "success")
    return redirect(url_for("profile.profile", user_id=user_id))


@profile_bp.route("/users/<int:user_id>", methods=["GET"])
def profile(user_id):
    viewer_id = session.get("user_id")
    is_own_profile = viewer_id == user_id

    connection = get_db_connection()
    try:
        with connection.cursor() as cur:
            # 1 - user info + average rating + number of reviews
            cur.execute(
                """
                SELECT u.user_id,
                       u.first_name,
                       u.last_name,
                       u.birth_date,
                       u.gender,
                       u.bio,
                       u.primary_language,
                       u.travel_style,
                       u.profile_photo_url,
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
            if user is None:
                abort(404, description="User can not be found.")

            # 2 - user's interests
            cur.execute(
                """
                SELECT i.name
                FROM UserInterest ui
                JOIN Interest i ON i.interest_id = ui.interest_id
                WHERE ui.user_id = %s
                ORDER BY i.name;
                """,
                (user_id,),
            )
            interests = [row["name"] for row in cur.fetchall()]

            # 3 - user's trips (include private trips only on own profile)
            # 3 - user's trips (include private trips only on own profile)
            visibility_clause = "" if is_own_profile else "AND t.visibility = 'public'"
            cur.execute(
                f"""
                SELECT t.trip_id,
                       t.destination_id,
                       t.start_date,
                       t.end_date,
                       t.travel_style,
                       t.visibility,
                       CASE
                           WHEN CURRENT_DATE BETWEEN t.start_date AND t.end_date THEN 'active'
                           WHEN t.start_date > CURRENT_DATE THEN 'upcoming'
                           ELSE 'past'
                       END AS trip_status,
                       d.name AS city,
                       c.name AS country_name,
                       COALESCE(ov.max_overlap_days, 0) AS overlap_days,
                       EXISTS (
                           SELECT 1
                           FROM Match m
                           JOIN Trip mt ON mt.trip_id = m.target_trip_id
                           WHERE m.requester_trip_id = t.trip_id
                             AND mt.user_id = %(viewer_id)s
                             AND m.status = 'pending'
                       ) AS has_incoming_request
                FROM Trip t
                JOIN Destination d ON d.destination_id = t.destination_id
                JOIN Country c     ON c.country_id = d.country_id
                LEFT JOIN LATERAL (
                    SELECT MAX(
                        LEAST(t.end_date, mt.end_date)
                        - GREATEST(t.start_date, mt.start_date) + 1
                    ) AS max_overlap_days
                    FROM Trip mt
                    WHERE mt.user_id = %(viewer_id)s
                      AND mt.destination_id = t.destination_id
                      AND mt.start_date <= t.end_date
                      AND mt.end_date   >= t.start_date
                ) ov ON %(viewer_id)s IS NOT NULL AND NOT %(is_own)s
                WHERE t.user_id = %(target_id)s
                  {visibility_clause}
                ORDER BY t.start_date DESC;
                """,
                {
                    "target_id": user_id,
                    "viewer_id": viewer_id,
                    "is_own": is_own_profile,
                },
            )

            all_trips = cur.fetchall()
            active_trips = [t for t in all_trips if t["trip_status"] == "active"]
            active_trips.reverse()  # started earliest first
            upcoming_trips = [t for t in all_trips if t["trip_status"] == "upcoming"]
            upcoming_trips.reverse()  # soonest upcoming trip first
            past_trips = [t for t in all_trips if t["trip_status"] == "past"]

            # 4 - reviews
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

            #5 - the viewer's own review of this user (so they can edit or delete it)
            my_review = None
            if viewer_id is not None and not is_own_profile:
                cur.execute(
                    """
                    SELECT rating, comment
                    FROM Review
                    WHERE reviewer_id = %s AND reviewed_user_id = %s;
                    """,
                    (viewer_id, user_id),
                )
                my_review = cur.fetchone()
    finally:
        connection.close()

    age = None
    if user["birth_date"]:
        today = date.today()
        bd = user["birth_date"]
        age = today.year - bd.year - ((today.month, today.day) < (bd.month, bd.day))

    return render_template(
        "profile.html",
        user=user,
        age=age,
        interests=interests,
        active_trips=active_trips,
        upcoming_trips=upcoming_trips,
        past_trips=past_trips,
        reviews=reviews,
        my_review=my_review,
        is_own_profile=is_own_profile,
    )


@profile_bp.route("/users/<int:user_id>/reviews", methods=["POST"])
@login_required
def add_review(user_id):
    reviewer_id = session.get("user_id")

    comment = request.form.get("comment", "").strip() or None

    try:
        rating = int(request.form.get("rating", ""))
    except ValueError:
        flash("Please choose a rating.", "error")
        return redirect(url_for("profile.profile", user_id=user_id))

    connection = get_db_connection()
    try:
        with connection.cursor() as cur:
            # accepted match + end of the trip, used SELECT 1 to check if there is at least one record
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
                flash(
                    "You can only review travelers you had an accepted match with, after both trips ended.",
                    "error",
                )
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


@profile_bp.route("/users/<int:user_id>/reviews/update", methods=["POST"])
@login_required
def update_review(user_id):
    reviewer_id = session["user_id"]

    comment = request.form.get("comment", "").strip() or None

    try:
        rating = int(request.form.get("rating", ""))
    except ValueError:
        rating = None

    if rating not in (1, 2, 3, 4, 5):
        flash("Please choose a rating between 1 and 5.", "error")
        return redirect(url_for("profile.profile", user_id=user_id))
    if comment and len(comment) > 1000:
        flash("Comment can be at most 1000 characters.", "error")
        return redirect(url_for("profile.profile", user_id=user_id))

    connection = get_db_connection()
    try:
        with connection.cursor() as cur:
            #reviewer_id = the logged in user, so nobody can change someone else's review
            cur.execute(
                """
                UPDATE Review
                SET rating = %s, comment = %s
                WHERE reviewer_id = %s AND reviewed_user_id = %s;
                """,
                (rating, comment, reviewer_id, user_id)
            )

            updated = cur.rowcount > 0
        connection.commit()

    except psycopg.Error as exc:
        connection.rollback()
        flash(f"Database error: {exc.diag.message_primary}", "error")
        return redirect(url_for("profile.profile", user_id=user_id))
    
    finally:
        connection.close()


    if updated:
        flash("Your review has been updated.", "success")
    else:
        flash("You have not reviewed this traveler yet.", "error")

    return redirect(url_for("profile.profile", user_id=user_id))        



@profile_bp.route("/users/<int:user_id>/reviews/delete", methods=["POST"])
@login_required
def delete_review(user_id):
    reviewer_id = session["user_id"]

    connection = get_db_connection()
    try:
        with connection.cursor() as cur:
            cur.execute(
                """
                DELETE FROM Review
                WHERE reviewer_id = %s AND reviewed_user_id = %s;
                """,
                (reviewer_id, user_id)
            )
            deleted = cur.rowcount > 0
        connection.commit()

    except psycopg.Error as exc:
        connection.rollback()
        flash(f"Database error: {exc.diag.message_primary}", "error")
        return redirect(url_for("profile.profile", user_id=user_id))

    finally:
        connection.close()

    if deleted:
        flash("Your review has been deleted.", "success")
    else:
        flash("You have not reviewed this traveler yet.", "error")

    return redirect(url_for("profile.profile", user_id=user_id))



@profile_bp.route("/top-travelers", methods=["GET"])
def top_travelers_q03():
    connection = get_db_connection()
    try:
        with connection.cursor() as cur:
            # Q-03: top rated travelers with at least 3 reviews
            cur.execute("""
                SELECT u.user_id,
                       u.first_name || ' ' || u.last_name AS full_name,
                       COUNT(*)                AS review_count,
                       ROUND(AVG(r.rating), 2) AS avg_rating
                FROM Review r
                JOIN "User" u ON u.user_id = r.reviewed_user_id
                WHERE u.account_status = 'active'
                GROUP BY u.user_id, u.first_name, u.last_name
                HAVING COUNT(*) >= 3
                ORDER BY avg_rating DESC, review_count DESC
                LIMIT 10;
                """)
            travelers = cur.fetchall()
    finally:
        connection.close()

    return render_template("top_travelers_q03.html", travelers=travelers)
