import os
from flask import Flask
from .trips import trips_bp
from .auth import auth_bp


app = Flask(__name__)
app.secret_key = os.getenv("JWT_SECRET_KEY", "dev-secret-key")

app.register_blueprint(trips_bp)
app.register_blueprint(auth_bp)
