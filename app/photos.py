# Profile photos
# Users can upload a photo (saved under app/static/uploads/avatars) or paste an image link
# User.profile_photo_url then holds either "/static/uploads/avatars/<file>" or an http(s) link

import os
import secrets

import psycopg
from flask import session

from .db import get_db_connection

UPLOAD_DIR = os.path.join(os.path.dirname(__file__), "static", "uploads", "avatars")
UPLOAD_URL_PREFIX = "/static/uploads/avatars/"
MAX_PHOTO_BYTES = 2 * 1024 * 1024  # 2 MB


def _image_type(data):
    # Looks at the first bytes of the file (not its name) to see if it is really an image (for safety)
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"

    return None


def read_uploaded_photo(file):
    # Checks an uploaded file. Returns (data, extension, error message or None)
    data = file.read(MAX_PHOTO_BYTES + 1)
    if len(data) > MAX_PHOTO_BYTES:
        return None, None, "The photo can be at most 2 MB."
    extension = _image_type(data)

    if extension is None:
        return None, None, "The photo must be a JPG, PNG, GIF or WEBP image."

    return data, extension, None


def save_photo(data, extension, user_id):
    # Writes the photo with a new random name and returns its URL for the database.
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    filename = f"{user_id}_{secrets.token_hex(8)}.{extension}"  # never the user's own file name
    with open(os.path.join(UPLOAD_DIR, filename), "wb") as out:
        out.write(data)
    return UPLOAD_URL_PREFIX + filename


def is_uploaded_photo(url):
    return bool(url) and url.startswith(UPLOAD_URL_PREFIX)


def delete_uploaded_photo(url):
    # Removes a photo file we saved before, links to other websites are left alone.
    if not is_uploaded_photo(url):
        return
    path = os.path.join(UPLOAD_DIR, os.path.basename(url))
    try:
        os.remove(path)
    except FileNotFoundError:
        pass


def photo_src(url):
    # jinja filter: the URL if it can be shown as a photo, otherwise None (show initials)
    if url and (url.startswith(("http://", "https://")) or is_uploaded_photo(url)):
        return url
    return None


def inject_nav_user():
    # Gives every template `nav_user` (name initials and photo) for the small avatar in the menu
    user_id = session.get("user_id")
    if user_id is None:
        return {"nav_user": None}

    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor() as cur:
            cur.execute(
                'SELECT first_name, last_name, profile_photo_url FROM "User" WHERE user_id = %s;',
                (user_id,),
            )
            row = cur.fetchone()
    except psycopg.Error:
        return {"nav_user": None}  # the menu must never break the page
    finally:
        if conn is not None:
            conn.close()

    if row is None:
        return {"nav_user": None}
    initials = ((row["first_name"] or "")[:1] + (row["last_name"] or "")[:1]).upper()
    return {
        "nav_user": {"initials": initials, "photo": photo_src(row["profile_photo_url"])}
    }

