from functools import wraps

import bcrypt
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

from .db import get_db_connection

auth_bp = Blueprint("auth", __name__)


def _get_authenticated_user():
    """Validate the session user live against PostgreSQL; abort 401/403 if invalid."""
    user_id = session.get("user_id")
    if user_id is None:
        abort(401)

    connection = get_db_connection()
    try:
        with connection.cursor() as cur:
            cur.execute(
                """
                SELECT user_id, first_name, role, account_status
                FROM "User"
                WHERE user_id = %s;
                """,
                (user_id,),
            )
            user = cur.fetchone()
    finally:
        connection.close()

    if user is None:
        session.clear()
        abort(401)

    if user["account_status"] == "suspended":
        session.clear()
        abort(403)

    session["first_name"] = user["first_name"]
    session["role"] = user["role"]
    return user


def login_required(view_func):
    """Ensure the user is logged in and their account exists and is not suspended."""

    @wraps(view_func)
    def wrapped(*args, **kwargs):
        _get_authenticated_user()
        return view_func(*args, **kwargs)

    return wrapped


def admin_required(view_func):
    """Ensure the user is logged in and has an active admin account in PostgreSQL."""

    @wraps(view_func)
    def wrapped(*args, **kwargs):
        user = _get_authenticated_user()
        if user["role"] != "admin" or user["account_status"] != "active":
            abort(403)
        return view_func(*args, **kwargs)

    return wrapped


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template("register.html", form={})

    # 1- read from form
    first_name = request.form.get("first_name", "").strip()
    last_name = request.form.get("last_name", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    # 2- check for any missing
    if not all([first_name, last_name, email, password]):
        flash("All fields are required.", "error")
        return render_template("register.html", form=request.form), 400

    # 3- hash the password
    password_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode(
        "utf-8"
    )

    # 4- add to database
    connection = get_db_connection()
    try:
        with connection.cursor() as cur:
            cur.execute(
                """
                INSERT INTO "User" (email, password_hash, first_name, last_name)
                VALUES (%s, %s, %s, %s)
                RETURNING user_id;
                """,
                (email, password_hash, first_name, last_name),
            )
        connection.commit()

    except psycopg.errors.UniqueViolation:
        connection.rollback()
        flash("This e-mail is already registered.", "error")
        return render_template("register.html", form=request.form), 400

    except psycopg.Error as exc:
        connection.rollback()
        flash(f"Database error: {exc.diag.message_primary}", "error")
        return render_template("register.html", form=request.form), 400

    finally:
        connection.close()

    # 5- success, go back to form
    flash("Account created!", "success")
    return redirect(url_for("auth.login"))


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html")

    # 1- read from form
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    if not email or not password:
        flash("E-mail and password are required.", "error")
        return render_template("login.html"), 401

    # 2- find the user by email
    connection = get_db_connection()
    try:
        with connection.cursor() as cur:
            cur.execute(
                """
                SELECT user_id, first_name, password_hash, role, account_status
                FROM "User"
                WHERE email = %s;
                """,
                (email,),  # , is added to make tuple
            )

            user = cur.fetchone()
    finally:
        connection.close()

    # 3- check the password
    password_ok = False
    if user is not None:
        try:
            password_ok = bcrypt.checkpw(
                password.encode("utf-8"), user["password_hash"].encode("utf-8")
            )
        except ValueError:
            password_ok = False

    if not password_ok:
        flash("Wrong e-mail or password.", "error")
        return render_template("login.html"), 401

    # 4- suspended accounts can not login
    if user["account_status"] == "suspended":
        flash("This account is suspended.", "error")
        return render_template("login.html"), 403

    # 5- remember the user
    session["user_id"] = user["user_id"]
    session["first_name"] = user["first_name"]
    session["role"] = user["role"]
    flash(f"Welcome, {user['first_name']}!", "success")

    return redirect(url_for("trips.index"))


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("auth.login"))
