from flask import Flask, session
import os

from .activity import activity_bp
from .admin import admin_bp
from .auth import auth_bp
from .messages import messages_bp
from .notifications import notifications_bp
from .mytrips import mytrips_bp
from .profile import profile_bp
from .recommendations import recommendations_bp
from .trips import trips_bp
from .destination import destination_bp

app = Flask(__name__)
app.secret_key = os.getenv("JWT_SECRET_KEY", "dev-secret-key")

app.register_blueprint(trips_bp)
app.register_blueprint(auth_bp)
app.register_blueprint(profile_bp)
app.register_blueprint(recommendations_bp)
app.register_blueprint(notifications_bp)
app.register_blueprint(destination_bp)
app.register_blueprint(mytrips_bp)
app.register_blueprint(activity_bp)
app.register_blueprint(messages_bp)
app.register_blueprint(admin_bp)
