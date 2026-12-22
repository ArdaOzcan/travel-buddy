import os

from flask import Flask, jsonify, render_template, request, session

from .activity import activity_bp
from .admin import admin_bp
from .auth import auth_bp
from .buddies import buddies_bp
from .destination import destination_bp
from .group_chat import group_chat_blueprint
from .messages import messages_bp
from .notifications import notifications_bp
from .photos import inject_nav_user, photo_src
from .profile import profile_bp
from .recommendations import recommendations_bp
from .reports import reports_bp
from .trips import trips_bp

app = Flask(__name__)
app.secret_key = os.getenv("JWT_SECRET_KEY", "dev-secret-key")

# Profile photos: the |photo_src filter in templates and the small avatar in the menu.
app.add_template_filter(photo_src, "photo_src")
app.context_processor(inject_nav_user)


@app.after_request
def dont_cache_pages(response):
    # without this, the back button shows the old pages after logout
    if session.get("user_id") and response.mimetype == "text/html":
        response.headers["Cache-Control"] = "no-store"
    return response


def _wants_json_response() -> bool:
    if request.is_json:
        return True
    best = request.accept_mimetypes.best_match(["application/json", "text/html"])
    return (
        best == "application/json"
        and request.accept_mimetypes[best] > request.accept_mimetypes["text/html"]
    )


@app.errorhandler(401)
def handle_unauthorized(err):
    if _wants_json_response():
        return (
            jsonify(
                {
                    "error": "Unauthorized",
                    "message": "Authentication is required to access this resource.",
                }
            ),
            401,
        )
    return render_template("401.html"), 401


@app.errorhandler(403)
def handle_forbidden(err):
    if _wants_json_response():
        return (
            jsonify(
                {
                    "error": "Forbidden",
                    "message": "You do not have permission to access this resource.",
                }
            ),
            403,
        )
    return render_template("403.html"), 403


app.register_blueprint(trips_bp)
app.register_blueprint(auth_bp)
app.register_blueprint(profile_bp)
app.register_blueprint(recommendations_bp)
app.register_blueprint(notifications_bp)
app.register_blueprint(destination_bp)
app.register_blueprint(activity_bp)
app.register_blueprint(messages_bp)
app.register_blueprint(admin_bp)
app.register_blueprint(group_chat_blueprint)
app.register_blueprint(reports_bp)
app.register_blueprint(buddies_bp)
