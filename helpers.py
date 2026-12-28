import os
from functools import wraps
from uuid import uuid4

import mysql.connector
from flask import current_app, flash, g, redirect, session, url_for
from mysql.connector import Error as MySQLError
from werkzeug.utils import secure_filename

ORGANIZATION_TYPE_OPTIONS = [
    "Non-Governmental Organization (NGO)",
    "Government Organization",
    "International Non-Governmental Organization (INGO)",
    "United Nations Agency",
    "Non-Profit / Charity Foundation",
    "Red Cross / Emergency Relief",
    "Community / Youth Club",
    "Educational Institution / School",
    "Private / Corporate Social Responsibility (CSR)",
]


# Database helpers

def connect_db(with_database=True):
    socket_path = "/Applications/XAMPP/xamppfiles/var/mysql/mysql.sock"
    user = current_app.config["MYSQL_USER"]
    password = current_app.config["MYSQL_PASSWORD"]
    if os.path.exists(socket_path):
        cfg = {
            "unix_socket": socket_path,
            "user": user,
            "password": password,
            "connection_timeout": 3,
        }
    else:
        cfg = {
            "host": "127.0.0.1",
            "port": 3306,
            "user": user,
            "password": password,
            "connection_timeout": 3,
        }
    if with_database:
        cfg["database"] = current_app.config["MYSQL_DATABASE"]
    try:
        return mysql.connector.connect(**cfg)
    except MySQLError:
        raise MySQLError("Cannot connect to MySQL. Please start MySQL in XAMPP and try again.")


def get_db():
    if "db" not in g:
        g.db = connect_db()
    return g.db


def run(query, values=()):
    cursor = get_db().cursor(dictionary=True, buffered=True)
    cursor.execute(query.replace("?", "%s"), values)
    return cursor


def commit():
    get_db().commit()


def close_db(error=None):
    conn = g.pop("db", None)
    if conn:
        try:
            conn.close()
        except Exception:
            pass


# Auth, upload, ownership, and review helpers

def require(*roles):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if "user_id" not in session:
                return redirect(url_for("login"))
            if roles and session.get("role") not in roles:
                flash("You do not have permission for this page.", "danger")
                return redirect(url_for("home"))
            return view(*args, **kwargs)
        return wrapped
    return decorator


def save_image(upload):
    if not upload or not upload.filename:
        return None
    ext = upload.filename.rsplit(".", 1)[-1].lower() if "." in upload.filename else ""
    if ext not in {"png", "jpg", "jpeg", "gif", "webp"}:
        return False
    filename = f"{uuid4().hex}_{secure_filename(upload.filename)}"
    upload.save(os.path.join(current_app.config["UPLOAD_FOLDER"], filename))
    return f"uploads/{filename}"


def owns(task):
    return session.get("role") == "admin" or (task and task["organization_id"] == session.get("user_id"))


def get_volunteer_reviews(volunteer_id):
    try:
        return run(
            "SELECT applications.rating, applications.review_text, tasks.title AS task_title, "
            "COALESCE(organization_profiles.organization_name, users.name, 'Organization') AS organization_name "
            "FROM applications "
            "JOIN tasks ON tasks.id = applications.task_id "
            "LEFT JOIN users ON users.id = tasks.organization_id "
            "LEFT JOIN organization_profiles ON organization_profiles.user_id = tasks.organization_id "
            "WHERE applications.volunteer_id = ? AND applications.status = 'Completed' "
            "AND applications.review_text IS NOT NULL AND applications.review_text != '' "
            "ORDER BY applications.id DESC",
            (volunteer_id,),
        ).fetchall()
    except MySQLError:
        return []


def get_education_lists():
    try:
        rows = run("SELECT name, category, rank_level FROM education ORDER BY rank_level ASC, id ASC").fetchall()
    except MySQLError:
        rows = []

    v_opts = [r["name"] for r in rows if r["category"] in ("volunteer", "both")]
    t_opts = [r["name"] for r in rows if r["category"] in ("task", "both")]
    v_ranks = {r["name"]: r["rank_level"] for r in rows if r["category"] in ("volunteer", "both")}
    t_ranks = {r["name"]: r["rank_level"] for r in rows if r["category"] in ("task", "both")}
    return v_opts, t_opts, v_ranks, t_ranks


def nav_context():
    photo = None
    unread_count = 0
    user_id = session.get("user_id")
    role = session.get("role")

    if user_id:
        try:
            row = run(
                "SELECT COUNT(*) AS unread FROM notifications WHERE user_id=? AND is_read=0",
                (user_id,),
            ).fetchone()
            if row:
                unread_count = row["unread"]

            if role == "volunteer":
                p = run("SELECT photo_filename FROM volunteer_profiles WHERE user_id=?", (user_id,)).fetchone()
                photo = p["photo_filename"] if p else None
            elif role == "admin":
                p = run("SELECT photo_filename FROM users WHERE id=?", (user_id,)).fetchone()
                photo = p["photo_filename"] if p else None
            elif role == "organization":
                p = run("SELECT logo_filename FROM organization_profiles WHERE user_id=?", (user_id,)).fetchone()
                photo = p["logo_filename"] if p else None
        except MySQLError:
            pass

    v_opts, t_opts, _, _ = get_education_lists()
    return {
        "nav_photo": photo,
        "unread_notifications": unread_count,
        "VOLUNTEER_EDUCATION_OPTIONS": v_opts,
        "TASK_MIN_EDUCATION_OPTIONS": t_opts,
        "ORGANIZATION_TYPE_OPTIONS": ORGANIZATION_TYPE_OPTIONS,
    }
