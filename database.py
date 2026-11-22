import os
import re

import mysql.connector
from flask import current_app, g
from mysql.connector import Error as MySQLError
from werkzeug.security import generate_password_hash


def connect_db(with_database=True):
    socket_path = "/Applications/XAMPP/xamppfiles/var/mysql/mysql.sock"
    user     = current_app.config["MYSQL_USER"]
    password = current_app.config["MYSQL_PASSWORD"]

    if os.path.exists(socket_path):
        cfg = {
            "unix_socket":        socket_path,
            "user":               user,
            "password":           password,
            "connection_timeout": 3,
        }
    else:
        cfg = {
            "host":               "127.0.0.1",
            "port":               3306,
            "user":               user,
            "password":           password,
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


def _add_column_if_missing(table, column, definition):
    exists = run(
        "SELECT COUNT(*) AS n FROM information_schema.columns "
        "WHERE table_schema=DATABASE() AND table_name=? AND column_name=?",
        (table, column),
    ).fetchone()
    if exists["n"] == 0:
        run(f"ALTER TABLE `{table}` ADD `{column}` {definition}")


def init_db():
    try:
        db_name = current_app.config["MYSQL_DATABASE"]
        if not re.fullmatch(r"[A-Za-z0-9_]+", db_name):
            raise ValueError("Invalid database name.")

        conn = connect_db(with_database=False)
        cur  = conn.cursor()
        cur.execute(f"CREATE DATABASE IF NOT EXISTS `{db_name}` CHARACTER SET utf8mb4")
        conn.commit()
        cur.close()
        conn.close()

        os.makedirs(current_app.config["UPLOAD_FOLDER"], exist_ok=True)

        with current_app.open_resource("schema.sql") as f:
            for stmt in f.read().decode().split(";"):
                if stmt.strip():
                    run(stmt)

        migrations = [
            ("users",                 "username",         "VARCHAR(60) NULL UNIQUE AFTER name"),
            ("users",                 "photo_filename",    "VARCHAR(255) NULL"),
            ("applications",          "review_text",       "TEXT NULL"),
            ("applications",          "rating",            "INT NULL DEFAULT 5"),
            ("applications",          "updated_at",        "TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"),
            ("volunteer_profiles",    "education_level",   "VARCHAR(100) NULL DEFAULT 'Intermediate (10+2) / High School'"),
            ("tasks",                 "min_education",     "VARCHAR(100) NULL DEFAULT 'No Formal Education Required'"),
            ("notifications",         "link_url",          "VARCHAR(255) NULL"),
            ("organization_profiles", "organization_type", "VARCHAR(100) NULL DEFAULT 'Non-Governmental Organization (NGO)'"),
            ("organization_profiles", "contact_email",     "VARCHAR(190) NULL"),
        ]
        for table, column, definition in migrations:
            _add_column_if_missing(table, column, definition)

        default_skills = (
            "Communication,Teaching,First Aid,Computer,Programming,Graphic Design,"
            "Photography,Cooking,Driving,Organizing,Teamwork,Gardening,Fundraising,"
            "Social Media,Translation,Accounting,Counselling,Childcare,Elder Care,"
            "Event Planning,Cleaning,Research"
        )
        for skill in default_skills.split(","):
            run("INSERT INTO skill_catalog(name) VALUES(?) ON DUPLICATE KEY UPDATE name=name", (skill,))

        default_interests = (
            "Education,Technology,Environment,Community,Food Support,Health,Sports,"
            "Animals,Arts,Music,Reading,Youth,Women Empowerment,Disaster Relief,Culture,Outdoors"
        )
        for interest in default_interests.split(","):
            run("INSERT INTO interest_catalog(name) VALUES(?) ON DUPLICATE KEY UPDATE name=name", (interest,))

        education_levels = [
            ("Uneducated / Basic Literacy",      "volunteer", 1),
            ("SEE / SLC (Secondary School)",      "both",      2),
            ("Intermediate (10+2) / High School", "both",      3),
            ("Bachelor's Running",                "volunteer", 4),
            ("Bachelor's Level",                  "task",      4),
            ("Bachelor's Degree",                 "volunteer", 5),
            ("Master's Running",                  "volunteer", 6),
            ("Master's Level",                    "task",      6),
            ("Master's Degree",                   "volunteer", 7),
            ("M.Phil / Ph.D.",                    "volunteer", 8),
            ("Ph.D. / Specialised Degree",        "task",      8),
            ("No Formal Education Required",       "task",      1),
        ]
        for name, category, rank in education_levels:
            run(
                "INSERT INTO education_catalog(name, category, rank_level) VALUES(?,?,?) "
                "ON DUPLICATE KEY UPDATE category=category",
                (name, category, rank),
            )

        if not run("SELECT id FROM users WHERE email=?", ("admin@gmail.com",)).fetchone():
            run(
                "INSERT INTO users(name,username,email,password,role) VALUES(?,?,?,?,?)",
                ("System Administrator", "admin", "admin@gmail.com",
                 generate_password_hash("admin123"), "admin"),
            )

        commit()
    except (MySQLError, ValueError) as error:
        current_app.logger.warning("DB init: %s", error)
