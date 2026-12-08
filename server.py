#!/usr/bin/env python3
"""
GovShield - Government Service Portal
Web server + database (uses only Python's built-in libraries, nothing to install)

START THE PORTAL
    python server.py                 then open  http://localhost:8000
    python server.py --port 8080     use another port

USE THE TERMINAL AS A DATABASE
    While the server is running you get a  govshield>  prompt:
        show                         show applications and payments
        show applications            show only applications
        show payments                show only payments
        sql SELECT * FROM payments   run any read-only SQL query
        help                         list the commands
        quit                         stop the server

    Without starting the server you can also run:
        python server.py show
        python server.py show payments
        python server.py sql "SELECT status, COUNT(*) FROM applications GROUP BY status"
        python server.py reset       delete all data and start fresh

The data is stored in the file  govshield.db  (created next to this file).
"""

import argparse
import base64
import json
import hashlib
import hmac
import secrets
import time
import os
import re
import sqlite3
import sys
import threading
import traceback
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

import citizen_extras                       # sign-up with phone code, profile photo, application form
import pdf_document                         # PDF files for receipts, invoices and approved documents
import sms_gateway                          # SMS provider settings and one-time codes

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "govshield.db")
MAX_BODY = 10 * 1024          # requests bigger than 10 KB are refused
SESSION_TTL_SECONDS = 8 * 60 * 60
# Login tokens are signed with this key and need no stored session, so they survive restarts and Render wipes.
# Set GOVSHIELD_SECRET to a private value on a real server. The fallback is for the demo only.
SESSION_SECRET = os.environ.get("GOVSHIELD_SECRET", "govshield-demo-only-signing-key").encode("utf-8")
DEMO_PASSWORD_PREFIX = "GovDemo#"
# Administrators have their own accounts (table admin_users) and their own login page.
ADMIN_USERNAME = os.environ.get("GOVSHIELD_ADMIN_USER", "admin").strip() or "admin"
# Set GOVSHIELD_ADMIN_PASSWORD on the server. The fallback is for the local demo only.
ADMIN_PASSWORD = os.environ.get("GOVSHIELD_ADMIN_PASSWORD", "GovAdmin#2026")
APP_STATUSES = ("Pending", "Processing", "Approved", "Rejected")
ACTIVITY_ACTIONS = ("Track", "Document")     # citizen actions the portal reports itself

SERVICES = ["Birth Certificate", "Citizenship Certificate", "Trade Licence", "Other Certificate"]
PAYMENT_TYPES = ["Tax", "Electricity Bill", "Water Bill", "Gas Bill"]
PAYMENT_METHODS = ["bKash", "Nagad", "Card", "Wallet"]     # Wallet = the citizen's demo balance ("My balance")
# demo balance limits in BDT (no real money is moved anywhere)
WALLET_TOPUP_METHODS = ["bKash", "Nagad", "Card"]
# bKash, Nagad and Card need a payment reference the portal issued for this exact amount (issue_payment_ref)
REF_METHODS = ["bKash", "Nagad", "Card"]
PAYMENT_REF_TTL = 15 * 60                  # seconds a payment reference stays valid
PAYMENT_REF_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
WALLET_MIN_LOAD = 10
WALLET_MAX_LOAD = 50000
WALLET_MAX_BALANCE = 500000
# service fee in BDT, charged when the application is submitted (demo values, change here)
SERVICE_FEES = {"Birth Certificate": 400, "Citizenship Certificate": 500, "Trade Licence": 500, "Other Certificate": 400}

# ----------------------------------------------------------------------
# DATABASE
# ----------------------------------------------------------------------

SCHEMA = """
CREATE TABLE IF NOT EXISTS applications (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    app_code       TEXT UNIQUE,
    service        TEXT NOT NULL,
    applicant_name TEXT NOT NULL,
    national_id    TEXT NOT NULL,
    address        TEXT NOT NULL,
    status         TEXT NOT NULL DEFAULT 'Pending'
                   CHECK (status IN ('Pending', 'Processing', 'Approved', 'Rejected')),
    created_at     TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS authorized_users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name     TEXT NOT NULL,
    nid_number    TEXT NOT NULL UNIQUE,
    phone_number  TEXT NOT NULL,
    address       TEXT NOT NULL,
    password_salt TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    is_active     INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at    TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- Demo NID database: the only identities that are allowed to self-register.
CREATE TABLE IF NOT EXISTS nid_registry (
    nid_number   TEXT PRIMARY KEY CHECK (length(nid_number) = 10),
    full_name    TEXT NOT NULL,
    phone_number TEXT NOT NULL,
    address      TEXT NOT NULL
);

-- Payment references for bKash, Nagad and Card: issued by the portal for one amount, usable once.
CREATE TABLE IF NOT EXISTS payment_refs (
    reference  TEXT PRIMARY KEY,
    nid        TEXT NOT NULL,
    method     TEXT NOT NULL,
    amount     REAL NOT NULL,
    expires_at REAL NOT NULL,
    used_for   TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS payments (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    txn_code     TEXT UNIQUE,
    payment_type TEXT NOT NULL,
    reference_no TEXT NOT NULL,
    amount       REAL NOT NULL CHECK (amount > 0 AND amount <= 1000000),
    method       TEXT NOT NULL CHECK (method IN ('bKash', 'Nagad', 'Card', 'Wallet')),
    status       TEXT NOT NULL DEFAULT 'Paid',
    created_at   TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- Officer notes on an application (administrators only).
CREATE TABLE IF NOT EXISTS application_notes (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    app_code   TEXT NOT NULL,
    author     TEXT NOT NULL,
    note       TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- Every change to a citizen's demo balance (amount is negative for money going out).
CREATE TABLE IF NOT EXISTS wallet_ledger (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    nid           TEXT NOT NULL,
    entry_type    TEXT NOT NULL,
    amount        REAL NOT NULL,
    balance_after REAL NOT NULL,
    method        TEXT NOT NULL DEFAULT '',
    reference     TEXT NOT NULL DEFAULT '',
    created_at    TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- Logged-out tokens only. Login tokens are signed (kind = citizen or admin), so nothing else is stored for them.
CREATE TABLE IF NOT EXISTS revoked_sessions (
    token      TEXT PRIMARY KEY,
    expires_at REAL NOT NULL
);

-- Administrator accounts. Completely separate from citizen accounts (authorized_users).
CREATE TABLE IF NOT EXISTS admin_users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE,
    full_name     TEXT NOT NULL,
    password_salt TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    is_active     INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1))
);

-- Admin dashboard: one row per important action (login, logout, register, apply, pay).
CREATE TABLE IF NOT EXISTS audit_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_label  TEXT NOT NULL,
    ip_address  TEXT NOT NULL,
    action      TEXT NOT NULL,
    result      TEXT NOT NULL,
    severity    TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
"""

# demo applications that exist the first time the database is created
SEED_APPLICATIONS = [
    ("Birth Certificate", "Mithila Parvin", "Approved", "2026-10-01 10:00:00"),
    ("Trade Licence", "Mithila Parvin", "Processing", "2026-10-03 11:30:00"),
    ("Citizenship Certificate", "Mithila Parvin", "Pending", "2026-10-04 09:15:00"),
]



# Fictional demonstration identities only. Replace these with an authorized,
# lawfully obtained test-user roster before any real deployment.
DEMO_USERS = [
    ("Amina Rahman", "1000000001", "00000000001", "Demo Address 1, Sylhet"),
    ("Hasan Mahmud", "1000000002", "00000000002", "Demo Address 2, Dhaka"),
    ("Nusrat Jahan", "1000000003", "00000000003", "Demo Address 3, Chattogram"),
    ("Tanvir Ahmed", "1000000004", "00000000004", "Demo Address 4, Cumilla"),
    ("Fatema Akter", "1000000005", "00000000005", "Demo Address 5, Rajshahi"),
    ("Sakib Hossain", "1000000006", "00000000006", "Demo Address 6, Khulna"),
    ("Mim Sultana", "1000000007", "00000000007", "Demo Address 7, Barishal"),
    ("Imran Kabir", "1000000008", "00000000008", "Demo Address 8, Rangpur"),
    ("Sadia Islam", "1000000009", "00000000009", "Demo Address 9, Mymensingh"),
    ("Arif Hossain", "1000000010", "00000000010", "Demo Address 10, Sylhet"),
    ("Jannat Ara", "1000000011", "00000000011", "Demo Address 11, Dhaka"),
    ("Mehedi Hasan", "1000000012", "00000000012", "Demo Address 12, Bogura"),
    ("Rafiq Uddin", "1000000013", "00000000013", "Demo Address 13, Feni"),
    ("Sumaiya Noor", "1000000014", "00000000014", "Demo Address 14, Habiganj"),
    ("Abdullah Karim", "1000000015", "00000000015", "Demo Address 15, Sunamganj"),
]


# More fictional identities that exist ONLY in the demo NID database. They have no
# login account yet, so they can be used to try self-registration.
EXTRA_REGISTRY = [
    ("Rubina Yasmin", "1000000016", "01700000016", "Demo Address 16, Sylhet"),
    ("Kamrul Islam", "1000000017", "01700000017", "Demo Address 17, Dhaka"),
    ("Shirin Sultana", "1000000018", "01700000018", "Demo Address 18, Chattogram"),
    ("Nayeem Chowdhury", "1000000019", "01700000019", "Demo Address 19, Sylhet"),
    ("Lutfa Begum", "1000000020", "01700000020", "Demo Address 20, Moulvibazar"),
    ("Faisal Ahmed", "1000000021", "01700000021", "Demo Address 21, Rajshahi"),
    ("Tahmina Khatun", "1000000022", "01700000022", "Demo Address 22, Khulna"),
    ("Shahriar Alam", "1000000023", "01700000023", "Demo Address 23, Barishal"),
    ("Ruma Akter", "1000000024", "01700000024", "Demo Address 24, Rangpur"),
    ("Omar Faruk", "1000000025", "01700000025", "Demo Address 25, Cumilla"),
]


def seed_nid_registry(conn):
    """Fill the demo NID database. Safe to run on every start (existing rows are kept)."""
    for name, nid, phone, address in DEMO_USERS + EXTRA_REGISTRY:
        conn.execute(
            "INSERT OR IGNORE INTO nid_registry (nid_number, full_name, phone_number, address) VALUES (?, ?, ?, ?)",
            (nid, name, phone, address),
        )


def normalize_name(value):
    return " ".join(str(value).split()).casefold()


def normalize_phone(value):
    """Digits only; +88 / 88 country prefix removed. Returns '' if it is not an 11-digit number."""
    digits = re.sub(r"\D", "", str(value))
    if len(digits) == 13 and digits.startswith("88"):
        digits = digits[2:]
    return digits if re.fullmatch(r"\d{11}", digits) else ""


def validate_registration(data):
    errors = {}
    nid = str(data.get("nid", "")).strip()
    name = " ".join(str(data.get("name", "")).split())
    phone = normalize_phone(str(data.get("phone", "")).strip())
    password = str(data.get("password", ""))

    if not re.fullmatch(r"[0-9]{10}", nid):
        errors["nid"] = "NID must contain exactly 10 digits."
    if not 3 <= len(name) <= 100:
        errors["name"] = "Enter your full name (3 to 100 characters)."
    if not phone:
        errors["phone"] = "Enter an 11-digit phone number."
    if not 8 <= len(password) <= 128 or not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        errors["password"] = "Password must be 8-128 characters and include a letter and a number."
    return {"nid": nid, "name": name, "phone": phone, "password": password}, errors


def register_account(clean):
    """Create a login account only if NID + full name + phone all match the demo NID database."""
    conn = connect()
    try:
        with conn:
            record = conn.execute(
                "SELECT full_name, phone_number, address FROM nid_registry WHERE nid_number = ?",
                (clean["nid"],),
            ).fetchone()
            matches = (
                record is not None
                and normalize_name(record["full_name"]) == normalize_name(clean["name"])
                and normalize_phone(record["phone_number"]) == clean["phone"]
            )
            if not matches:
                # one generic message: do not reveal which field was wrong
                raise ApiError(400, "Registration failed: the NID, full name and phone number do not match the demo NID database.")
            if conn.execute("SELECT 1 FROM authorized_users WHERE nid_number = ?", (clean["nid"],)).fetchone():
                raise ApiError(409, "An account already exists for this NID. Please log in.")
            salt = secrets.token_hex(16)
            conn.execute(
                "INSERT INTO authorized_users (full_name, nid_number, phone_number, address, password_salt, password_hash, approval) VALUES (?, ?, ?, ?, ?, ?, 'pending')",
                (record["full_name"], clean["nid"], record["phone_number"], record["address"],
                 salt, password_digest(clean["password"], salt)),
            )
    except sqlite3.IntegrityError:
        raise ApiError(409, "An account already exists for this NID. Please log in.")
    finally:
        conn.close()


# small in-memory limiter so the NID database cannot be guessed by brute force
REGISTER_ATTEMPTS = {}     # ip -> list of timestamps
REGISTER_MAX = 10
REGISTER_WINDOW = 10 * 60


def register_rate_ok(ip):
    now = time.time()
    recent = [t for t in REGISTER_ATTEMPTS.get(ip, []) if now - t < REGISTER_WINDOW]
    if len(recent) >= REGISTER_MAX:
        REGISTER_ATTEMPTS[ip] = recent
        return False
    recent.append(now)
    REGISTER_ATTEMPTS[ip] = recent
    return True


def password_digest(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), 240000).hex()


def seed_authorized_users(conn):
    count = conn.execute("SELECT COUNT(*) FROM authorized_users").fetchone()[0]
    if count == 0:
        for i, (name, nid, phone, address) in enumerate(DEMO_USERS, start=1):
            salt = secrets.token_hex(16)
            password = "%s%04d" % (DEMO_PASSWORD_PREFIX, i)
            digest = password_digest(password, salt)
            conn.execute(
                "INSERT INTO authorized_users (full_name, nid_number, phone_number, address, password_salt, password_hash) VALUES (?, ?, ?, ?, ?, ?)",
                (name, nid, phone, address, salt, digest),
            )


def seed_admin_user(conn):
    """Creates or refreshes the single administrator account from the server settings."""
    salt = secrets.token_hex(16)
    digest = password_digest(ADMIN_PASSWORD, salt)
    conn.execute(
        "INSERT INTO admin_users (username, full_name, password_salt, password_hash) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(username) DO UPDATE SET password_salt = excluded.password_salt, "
        "password_hash = excluded.password_hash, is_active = 1",
        (ADMIN_USERNAME, "System Administrator", salt, digest),
    )


def authenticate_user(nid, password):
    conn = connect()
    try:
        row = conn.execute(
            "SELECT id, full_name, nid_number, password_salt, password_hash, is_active, approval FROM authorized_users WHERE nid_number = ?",
            (nid.strip(),),
        ).fetchone()
    finally:
        conn.close()
    if not row:
        return None
    candidate = password_digest(password, row["password_salt"])
    if not hmac.compare_digest(candidate, row["password_hash"]):
        return None
    return {"id": row["id"], "name": row["full_name"], "nid": row["nid_number"],
            "active": bool(row["is_active"]), "approval": row["approval"]}


def verify_token(token):
    """The payload of a genuine, signed token, or None. Does not check kind, expiry or logout."""
    if not token or "." not in token or not token.isascii():
        return None
    body, signature = token.rsplit(".", 1)
    expected = hmac.new(SESSION_SECRET, body.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        return None
    try:
        payload = json.loads(base64.urlsafe_b64decode((body + "=" * (-len(body) % 4)).encode("ascii")).decode("utf-8"))
    except ValueError:
        return None
    return payload if isinstance(payload, dict) else None


def create_session(kind, account_id):
    """Returns a signed login token for this account. Nothing is written to the database."""
    payload = {"k": kind, "a": account_id, "e": int(time.time() + SESSION_TTL_SECONDS)}
    body = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8")).decode("ascii").rstrip("=")
    signature = hmac.new(SESSION_SECRET, body.encode("ascii"), hashlib.sha256).hexdigest()
    return body + "." + signature


def end_session(token):
    """Logout: the token is remembered as revoked until it would have expired anyway."""
    payload = verify_token(token)
    if not payload:
        return
    conn = connect()
    try:
        with conn:
            conn.execute("DELETE FROM revoked_sessions WHERE expires_at < ?", (time.time(),))
            conn.execute("INSERT OR REPLACE INTO revoked_sessions (token, expires_at) VALUES (?, ?)",
                         (token, float(payload.get("e", 0))))
    finally:
        conn.close()


def session_account_id(kind, handler):
    """The account id behind the Bearer token, if the token is genuine, unexpired, not logged out and of this kind."""
    header = handler.headers.get("Authorization", "")
    token = header[7:].strip() if header.startswith("Bearer ") else ""
    payload = verify_token(token)
    if not payload or payload.get("k") != kind or payload.get("e", 0) < time.time():
        return None
    conn = connect()
    try:
        revoked = conn.execute("SELECT 1 FROM revoked_sessions WHERE token = ?", (token,)).fetchone()
    finally:
        conn.close()
    if revoked:
        return None
    return payload.get("a")


def session_user(handler):
    user_id = session_account_id("citizen", handler)
    if user_id is None:
        return None
    conn = connect()
    try:
        row = conn.execute("SELECT id, full_name, nid_number, is_active FROM authorized_users WHERE id = ?", (user_id,)).fetchone()
    finally:
        conn.close()
    if not row or not row["is_active"]:
        return None
    return {"id": row["id"], "name": row["full_name"], "nid": row["nid_number"]}

def authenticate_admin(username, password):
    conn = connect()
    try:
        row = conn.execute(
            "SELECT id, username, full_name, password_salt, password_hash, is_active FROM admin_users WHERE username = ?",
            (username,),
        ).fetchone()
    finally:
        conn.close()
    if not row or not row["is_active"]:
        return None
    candidate = password_digest(password, row["password_salt"])
    if not hmac.compare_digest(candidate, row["password_hash"]):
        return None
    return {"id": row["id"], "username": row["username"], "name": row["full_name"]}


def admin_session_user(handler):
    admin_id = session_account_id("admin", handler)
    if admin_id is None:
        return None
    conn = connect()
    try:
        row = conn.execute("SELECT id, username, full_name, is_active FROM admin_users WHERE id = ?", (admin_id,)).fetchone()
    finally:
        conn.close()
    if not row or not row["is_active"]:
        return None
    return {"id": row["id"], "username": row["username"], "name": row["full_name"]}

def connect(read_only=False):
    if read_only:
        conn = sqlite3.connect(Path(DB_PATH).as_uri() + "?mode=ro", uri=True, timeout=10)
    else:
        conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def seed_if_empty(conn):
    count = conn.execute("SELECT COUNT(*) FROM applications").fetchone()[0]
    if count == 0:
        for service, name, status, created in SEED_APPLICATIONS:
            conn.execute(
                "INSERT INTO applications (service, applicant_name, national_id, address, status, created_at) "
                "VALUES (?, ?, '', '', ?, ?)",
                (service, name, status, created),
            )
        conn.execute("UPDATE applications SET app_code = 'APP-' || (1000 + id) WHERE app_code IS NULL")


def ensure_column(conn, table, column, definition):
    """Adds a column to a table created by an older version (CREATE TABLE IF NOT EXISTS does not)."""
    names = [r[1] for r in conn.execute("PRAGMA table_info(%s)" % table).fetchall()]
    if column not in names:
        conn.execute("ALTER TABLE %s ADD COLUMN %s %s" % (table, column, definition))


PAYMENTS_TABLE_SQL = """CREATE TABLE payments_new (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    txn_code      TEXT UNIQUE,
    payment_type  TEXT NOT NULL,
    reference_no  TEXT NOT NULL,
    amount        REAL NOT NULL CHECK (amount > 0 AND amount <= 1000000),
    method        TEXT NOT NULL CHECK (method IN ('bKash', 'Nagad', 'Card', 'Wallet')),
    status        TEXT NOT NULL DEFAULT 'Paid',
    created_at    TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    payer_nid     TEXT NOT NULL DEFAULT '',
    review_status TEXT NOT NULL DEFAULT 'Unreviewed',
    review_note   TEXT NOT NULL DEFAULT '',
    reviewed_at   TEXT NOT NULL DEFAULT '',
    reviewed_by   TEXT NOT NULL DEFAULT ''
)"""


def migrate_payment_methods(conn):
    """Databases made before the Wallet method only allow bKash, Nagad and Card. SQLite cannot change a
    CHECK constraint, so the payments table is rebuilt once, keeping every row."""
    row = conn.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'payments'").fetchone()
    if not row or "'Wallet'" in row[0]:
        return
    columns = ", ".join(r[1] for r in conn.execute("PRAGMA table_info(payments)").fetchall())
    conn.execute("BEGIN")
    try:
        conn.execute(PAYMENTS_TABLE_SQL)
        conn.execute("INSERT INTO payments_new (%s) SELECT %s FROM payments" % (columns, columns))
        conn.execute("DROP TABLE payments")
        conn.execute("ALTER TABLE payments_new RENAME TO payments")
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise


def init_db():
    conn = connect()
    try:
        with conn:
            conn.executescript(SCHEMA)
            ensure_column(conn, "audit_log", "detail", "TEXT NOT NULL DEFAULT ''")
            ensure_column(conn, "payments", "payer_nid", "TEXT NOT NULL DEFAULT ''")
            ensure_column(conn, "payments", "review_status", "TEXT NOT NULL DEFAULT 'Unreviewed'")
            ensure_column(conn, "payments", "review_note", "TEXT NOT NULL DEFAULT ''")
            ensure_column(conn, "payments", "reviewed_at", "TEXT NOT NULL DEFAULT ''")
            ensure_column(conn, "payments", "reviewed_by", "TEXT NOT NULL DEFAULT ''")
            ensure_column(conn, "authorized_users", "wallet_balance", "REAL NOT NULL DEFAULT 0")
            ensure_column(conn, "applications", "user_id", "INTEGER NOT NULL DEFAULT 0")
            ensure_column(conn, "applications", "payment_txn", "TEXT NOT NULL DEFAULT ''")
            # applications saved before the owner was stored: link them to the citizen with the same NID
            conn.execute("""UPDATE applications SET user_id = (SELECT u.id FROM authorized_users u
                            WHERE u.nid_number = applications.national_id)
                            WHERE user_id = 0 AND national_id != ''
                              AND EXISTS (SELECT 1 FROM authorized_users u WHERE u.nid_number = applications.national_id)""")
            citizen_extras.ensure_schema(conn)
            seed_if_empty(conn)
            seed_authorized_users(conn)
            seed_admin_user(conn)
            seed_nid_registry(conn)
    finally:
        conn.close()
    # runs after the transaction above: the rebuild manages its own
    conn = connect()
    try:
        migrate_payment_methods(conn)
    finally:
        conn.close()


def reset_db():
    conn = connect()
    try:
        with conn:
            conn.executescript(SCHEMA)
            conn.execute("DELETE FROM applications")
            conn.execute("DELETE FROM payments")
            conn.execute("DELETE FROM application_notes")
            conn.execute("DELETE FROM wallet_ledger")
            conn.execute("UPDATE authorized_users SET wallet_balance = 0")
            conn.execute("DELETE FROM sqlite_sequence WHERE name IN ('applications', 'payments', 'application_notes', 'wallet_ledger')")
            seed_if_empty(conn)
    finally:
        conn.close()


def mask_nid(nid):
    if not nid:
        return "-"
    return "*" * max(len(nid) - 4, 0) + nid[-4:]


def application_json(row):
    return {
        "id": row["app_code"],
        "service": row["service"],
        "date": row["created_at"][:10],
        "status": row["status"],
        "name": row["applicant_name"],
        "nid": mask_nid(row["national_id"]),      # the browser never receives the full NID
        "address": row["address"],
        "paid": bool(row["payment_txn"]),
    }


def payment_json(row):
    return {
        "id": row["txn_code"],
        "type": row["payment_type"],
        "reference": row["reference_no"],
        "amount": "%.2f" % row["amount"],
        "method": row["method"],
        "status": row["status"],
        "date": row["created_at"],
    }


def admin_payment_json(row):
    data = payment_json(row)
    data["reviewStatus"] = row["review_status"]
    data["reviewNote"] = row["review_note"]
    data["reviewedAt"] = row["reviewed_at"]
    data["reviewedBy"] = row["reviewed_by"]
    return data


def list_applications():
    conn = connect()
    try:
        rows = conn.execute("""SELECT a.*, p.txn_code AS pay_txn, p.review_status AS pay_review,
                                      (SELECT COUNT(*) FROM application_notes n WHERE n.app_code = a.app_code) AS note_count
                               FROM applications a LEFT JOIN payments p ON p.txn_code = a.payment_txn
                               ORDER BY a.id DESC LIMIT 500""").fetchall()
        out = []
        for r in rows:
            data = application_json(r)
            data["paymentId"] = r["pay_txn"] or ""
            data["paymentReview"] = r["pay_review"] or ""
            data["notes"] = r["note_count"]
            out.append(data)
        return out
    finally:
        conn.close()


def list_payments():
    conn = connect()
    try:
        rows = conn.execute("SELECT * FROM payments ORDER BY id DESC LIMIT 500").fetchall()
        return [admin_payment_json(r) for r in rows]
    finally:
        conn.close()


def review_payment(txn_code, decision, note, reviewer):
    conn = connect()
    try:
        with conn:
            row = conn.execute("SELECT review_status FROM payments WHERE txn_code = ?", (txn_code,)).fetchone()
            if not row:
                raise ApiError(404, "Payment not found.")
            conn.execute("""UPDATE payments SET review_status = ?, review_note = ?,
                            reviewed_at = datetime('now', 'localtime'), reviewed_by = ? WHERE txn_code = ?""",
                         (decision, note, reviewer, txn_code))
            return row["review_status"]
    finally:
        conn.close()


def application_notes(app_code):
    conn = connect()
    try:
        if not conn.execute("SELECT 1 FROM applications WHERE app_code = ?", (app_code,)).fetchone():
            raise ApiError(404, "Application not found.")
        rows = conn.execute("SELECT * FROM application_notes WHERE app_code = ? ORDER BY id DESC LIMIT 100",
                            (app_code,)).fetchall()
        return [{"author": r["author"], "note": r["note"], "date": r["created_at"]} for r in rows]
    finally:
        conn.close()


def add_application_note(app_code, note, author):
    conn = connect()
    try:
        with conn:
            if not conn.execute("SELECT 1 FROM applications WHERE app_code = ?", (app_code,)).fetchone():
                raise ApiError(404, "Application not found.")
            conn.execute("INSERT INTO application_notes (app_code, author, note) VALUES (?, ?, ?)", (app_code, author, note))
    finally:
        conn.close()
    return application_notes(app_code)[0]


def citizen_applications(user_id):
    """Only the applications this citizen submitted."""
    conn = connect()
    try:
        rows = conn.execute("SELECT * FROM applications WHERE user_id = ? ORDER BY id DESC LIMIT 500", (user_id,)).fetchall()
        return [application_json(r) for r in rows]
    finally:
        conn.close()


def citizen_payments(nid):
    """Only the payments this citizen made."""
    conn = connect()
    try:
        rows = conn.execute("SELECT * FROM payments WHERE payer_nid = ? ORDER BY id DESC LIMIT 500", (nid,)).fetchall()
        return [payment_json(r) for r in rows]
    finally:
        conn.close()


def payment_receipt(txn_code, nid, name):
    """Money receipt for one payment. Returns None unless the payment belongs to this citizen."""
    conn = connect()
    try:
        row = conn.execute("SELECT * FROM payments WHERE txn_code = ? AND payer_nid = ?", (txn_code, nid)).fetchone()
    finally:
        conn.close()
    if not row:
        return None
    pay = payment_json(row)
    return {
        "receiptNo": pay["id"], "date": pay["date"], "office": "GovShield Demo Portal",
        "payerName": name, "payerNid": mask_nid(nid), "type": pay["type"], "reference": pay["reference"],
        "method": pay["method"], "amount": pay["amount"], "status": pay["status"], "demo": True,
    }


def create_application(clean, payment=None):
    """Saves the application. When payment is given, the fee is recorded in the same transaction."""
    conn = connect()
    try:
        with conn:
            extra = list(citizen_extras.APPLICATION_TEXT_KEYS)
            cur = conn.execute(
                "INSERT INTO applications (service, applicant_name, national_id, address, user_id, %s) VALUES (?, ?, ?, ?, ?, %s)"
                % (", ".join(extra), ", ".join(["?"] * len(extra))),
                [clean["service"], clean["name"], clean["nid"], clean["address"], clean.get("user_id", 0)]
                + [clean[key] for key in extra],
            )
            new_id = cur.lastrowid
            conn.execute("UPDATE applications SET app_code = 'APP-' || (1000 + id) WHERE id = ?", (new_id,))
            # the profile photo is copied into the application when it is submitted
            conn.execute(
                "UPDATE applications SET photo_data = (SELECT photo_data FROM authorized_users WHERE id = ?), "
                "photo_type = (SELECT photo_type FROM authorized_users WHERE id = ?) WHERE id = ?",
                (clean.get("user_id", 0), clean.get("user_id", 0), new_id))
            if payment:
                cur = conn.execute(
                    "INSERT INTO payments (payment_type, reference_no, amount, method, payer_nid) VALUES (?, ?, ?, ?, ?)",
                    ("Service Fee", "APP-%d" % (1000 + new_id), payment["amount"], payment["method"], payment["payer_nid"]),
                )
                pay_id = cur.lastrowid
                conn.execute("UPDATE payments SET txn_code = 'TXN-' || (10000000 + id) WHERE id = ?", (pay_id,))
                if payment["method"] in REF_METHODS:
                    use_payment_ref(conn, payment["payer_nid"], payment["method"], payment["amount"], payment["trx"],
                                    "TXN-%d" % (10000000 + pay_id), "payment_method")
                if payment["method"] == "Wallet":
                    # taken in this same transaction: if the balance is short, the application is not saved either
                    wallet_debit(conn, payment["payer_nid"], payment["amount"], "Service fee",
                                 "TXN-%d" % (10000000 + pay_id), "payment_method")
                conn.execute("UPDATE applications SET payment_txn = (SELECT txn_code FROM payments WHERE id = ?) WHERE id = ?",
                             (pay_id, new_id))
        row = conn.execute("SELECT * FROM applications WHERE id = ?", (new_id,)).fetchone()
        return application_json(row)
    finally:
        conn.close()


def service_fees_json():
    return [{"service": name, "fee": "%.2f" % fee} for name, fee in SERVICE_FEES.items()]


def application_invoice(app_code, user_id=None):
    """Invoice for a paid application. A citizen gets only their own (user_id given); administrators pass None."""
    conn = connect()
    try:
        sql = """SELECT a.app_code, a.service, a.applicant_name, a.national_id,
                        p.txn_code, p.amount, p.method, p.created_at
                 FROM applications a JOIN payments p ON p.txn_code = a.payment_txn
                 WHERE a.app_code = ?"""
        params = [app_code]
        if user_id is not None:
            sql += " AND a.user_id = ?"
            params.append(user_id)
        row = conn.execute(sql, params).fetchone()
    finally:
        conn.close()
    if not row:
        return None
    return {
        "invoiceNo": "INV-" + row["txn_code"][4:], "date": row["created_at"], "office": "GovShield Demo Portal",
        "applicationId": row["app_code"], "service": row["service"], "applicantName": row["applicant_name"],
        "nidMasked": mask_nid(row["national_id"]), "item": "Service fee: " + row["service"],
        "amount": "%.2f" % row["amount"], "method": row["method"], "transactionId": row["txn_code"],
        "status": "Paid", "demo": True,
    }


def payment_admin_detail(txn_code):
    """Administrator view of one payment: the payer's record, their payments and applications, and the linked application."""
    conn = connect()
    try:
        pay = conn.execute("SELECT * FROM payments WHERE txn_code = ?", (txn_code,)).fetchone()
        if not pay:
            return None
        nid = pay["payer_nid"]
        payer = conn.execute("SELECT * FROM authorized_users WHERE nid_number = ?", (nid,)).fetchone()
        app_row = conn.execute("SELECT * FROM applications WHERE payment_txn = ?", (txn_code,)).fetchone()
        history = conn.execute("SELECT * FROM payments WHERE payer_nid = ? ORDER BY id DESC LIMIT 100", (nid,)).fetchall()
        totals = conn.execute("SELECT COUNT(*) AS n, COALESCE(SUM(amount), 0) AS total FROM payments WHERE payer_nid = ?",
                              (nid,)).fetchone()
        apps = []
        if payer:
            apps = conn.execute("SELECT * FROM applications WHERE user_id = ? ORDER BY id DESC LIMIT 100",
                                (payer["id"],)).fetchall()
    finally:
        conn.close()
    if payer:
        payer_info = {
            "name": payer["full_name"], "nid": mask_nid(nid), "phone": mask_nid(payer["phone_number"]),
            "email": payer["email"] or "", "address": payer["address"], "registered": payer["created_at"],
            "approval": payer["approval"], "active": bool(payer["is_active"]),
        }
    else:
        payer_info = {"name": "", "nid": mask_nid(nid), "phone": "", "email": "", "address": "",
                      "registered": "", "approval": "", "active": False}
    return {
        "payment": admin_payment_json(pay),
        "payer": payer_info,
        "application": application_json(app_row) if app_row else None,
        "applications": [application_json(r) for r in apps],
        "payments": [payment_json(r) for r in history],
        "paymentCount": totals["n"],
        "paidTotal": "%.2f" % totals["total"],
    }


def admin_payment_document(txn_code):
    """Invoice for a payment that belongs to an application, otherwise the money receipt."""
    conn = connect()
    try:
        pay = conn.execute("SELECT payer_nid FROM payments WHERE txn_code = ?", (txn_code,)).fetchone()
        if not pay:
            return None
        app_row = conn.execute("SELECT app_code FROM applications WHERE payment_txn = ?", (txn_code,)).fetchone()
        payer = conn.execute("SELECT full_name FROM authorized_users WHERE nid_number = ?", (pay["payer_nid"],)).fetchone()
    finally:
        conn.close()
    if app_row:
        invoice = application_invoice(app_row["app_code"])
        if invoice:
            return dict(invoice, kind="invoice")
    receipt = payment_receipt(txn_code, pay["payer_nid"], payer["full_name"] if payer else "")
    return dict(receipt, kind="receipt") if receipt else None


def create_payment(clean):
    conn = connect()
    try:
        with conn:
            cur = conn.execute(
                "INSERT INTO payments (payment_type, reference_no, amount, method, payer_nid) VALUES (?, ?, ?, ?, ?)",
                (clean["type"], clean["reference"], clean["amount"], clean["method"], clean.get("payer_nid", "")),
            )
            new_id = cur.lastrowid
            conn.execute("UPDATE payments SET txn_code = 'TXN-' || (10000000 + id) WHERE id = ?", (new_id,))
            if clean["method"] in REF_METHODS:
                use_payment_ref(conn, clean.get("payer_nid", ""), clean["method"], clean["amount"], clean["trx"],
                                "TXN-%d" % (10000000 + new_id), "trx")
            if clean["method"] == "Wallet":
                wallet_debit(conn, clean.get("payer_nid", ""), clean["amount"], "Bill payment",
                             "TXN-%d" % (10000000 + new_id), "method")
        row = conn.execute("SELECT * FROM payments WHERE id = ?", (new_id,)).fetchone()
        return payment_json(row)
    finally:
        conn.close()


def application_document(app_code, user_id):
    """Approved document for one of the citizen's own applications. None unless it is approved."""
    conn = connect()
    try:
        row = conn.execute("SELECT * FROM applications WHERE app_code = ? AND user_id = ?", (app_code, user_id)).fetchone()
    finally:
        conn.close()
    if not row or row["status"] != "Approved":
        return None
    return {
        "service": row["service"], "reference": row["app_code"], "holder": row["applicant_name"],
        "nid": mask_nid(row["national_id"]), "date": row["created_at"][:10],
    }


# ----------------------------------------------------------------------
# DEMO WALLET ("My balance"): fake money for the demo, nothing is charged to a bank or card
# ----------------------------------------------------------------------

def wallet_debit(conn, nid, amount, entry_type, reference, field):
    """Takes money from the citizen's demo balance. Runs inside the caller's transaction, so a refusal undoes it."""
    cur = conn.execute(
        "UPDATE authorized_users SET wallet_balance = ROUND(wallet_balance - ?, 2) WHERE nid_number = ? AND wallet_balance >= ?",
        (amount, nid, amount),
    )
    if cur.rowcount != 1:
        message = "Your balance is not enough for this payment. Add money in My balance first."
        raise ApiError(400, message, {field: message})
    balance = conn.execute("SELECT wallet_balance FROM authorized_users WHERE nid_number = ?", (nid,)).fetchone()[0]
    conn.execute(
        "INSERT INTO wallet_ledger (nid, entry_type, amount, balance_after, method, reference) VALUES (?, ?, ?, ?, 'Wallet', ?)",
        (nid, entry_type, -amount, balance, reference),
    )


def wallet_json(user_nid):
    conn = connect()
    try:
        account = conn.execute("SELECT wallet_balance FROM authorized_users WHERE nid_number = ?", (user_nid,)).fetchone()
        rows = conn.execute("SELECT * FROM wallet_ledger WHERE nid = ? ORDER BY id DESC LIMIT 100", (user_nid,)).fetchall()
    finally:
        conn.close()
    return {
        "balance": "%.2f" % (account["wallet_balance"] if account else 0),
        "minLoad": "%.2f" % WALLET_MIN_LOAD,
        "maxLoad": "%.2f" % WALLET_MAX_LOAD,
        "maxBalance": "%.2f" % WALLET_MAX_BALANCE,
        "ledger": [
            {"reference": r["reference"], "type": r["entry_type"], "amount": "%.2f" % r["amount"],
             "balance": "%.2f" % r["balance_after"], "method": r["method"], "date": r["created_at"]}
            for r in rows
        ],
        "demo": True,
    }


def wallet_topup(user_nid, clean):
    """Adds demo money to the balance and records it in the ledger."""
    conn = connect()
    try:
        with conn:
            conn.execute("UPDATE authorized_users SET wallet_balance = ROUND(wallet_balance + ?, 2) WHERE nid_number = ?",
                         (clean["amount"], user_nid))
            account = conn.execute("SELECT wallet_balance FROM authorized_users WHERE nid_number = ?", (user_nid,)).fetchone()
            if not account:
                raise ApiError(404, "Account not found.")
            if account[0] > WALLET_MAX_BALANCE:
                message = "This top-up would take your balance above BDT %s." % format(WALLET_MAX_BALANCE, ",")
                raise ApiError(400, message, {"amount": message})
            cur = conn.execute(
                "INSERT INTO wallet_ledger (nid, entry_type, amount, balance_after, method) VALUES (?, 'Top-up', ?, ?, ?)",
                (user_nid, clean["amount"], account[0], clean["method"]),
            )
            conn.execute("UPDATE wallet_ledger SET reference = 'LOAD-' || (10000 + id) WHERE id = ?", (cur.lastrowid,))
            if clean["method"] in REF_METHODS:
                use_payment_ref(conn, user_nid, clean["method"], clean["amount"], clean["trx"],
                                "LOAD-%d" % (10000 + cur.lastrowid), "trx")
    finally:
        conn.close()
    return wallet_json(user_nid)


def validate_topup(data):
    errors = {}
    method = str(data.get("method", "")).strip()
    amount = None
    if method not in WALLET_TOPUP_METHODS:
        errors["method"] = "Choose bKash, Nagad or Card."
    try:
        value = Decimal(str(data.get("amount", "")).strip())
        if not value.is_finite() or not Decimal(WALLET_MIN_LOAD) <= value <= Decimal(WALLET_MAX_LOAD):
            errors["amount"] = "Enter an amount from 10 to 50,000."
        elif value != value.quantize(Decimal("0.01")):
            errors["amount"] = "Use at most 2 decimal places."
        else:
            amount = float(value)
    except InvalidOperation:
        errors["amount"] = "Enter an amount from 10 to 50,000."
    trx = ""
    if method in REF_METHODS:
        trx, trx_error = clean_payment_ref(data, method)
        if trx_error:
            errors["trx"] = trx_error
    return {"method": method, "amount": amount, "trx": trx}, errors


# ----------------------------------------------------------------------
# ADMIN AUDIT LOG (used by the Security Admin Dashboard)
# ----------------------------------------------------------------------

# which POST requests are written to the audit log, and the name shown in the dashboard
AUDIT_ACTIONS = {
    "/api/login": "Login",
    "/api/logout": "Logout",
    "/api/register": "Register",
    "/api/applications": "Application",
    "/api/payments": "Payment",
    "/api/wallet/topup": "Wallet top-up",
    "/api/admin/login": "Admin login",
    "/api/admin/logout": "Admin logout",
}


def record_audit(user_label, ip, action, result, severity, detail=""):
    conn = connect()
    try:
        with conn:
            conn.execute(
                "INSERT INTO audit_log (user_label, ip_address, action, result, severity, detail) VALUES (?, ?, ?, ?, ?, ?)",
                (user_label, ip, action, result, severity, detail),
            )
    finally:
        conn.close()


def count_recent_login_failures(ip, action="Login"):
    conn = connect()
    try:
        return conn.execute(
            "SELECT COUNT(*) FROM audit_log WHERE action = ? AND result = 'Failed' AND ip_address = ? "
            "AND created_at >= datetime('now', 'localtime', '-10 minutes')",
            (action, ip),
        ).fetchone()[0]
    finally:
        conn.close()


def admin_summary():
    conn = connect()
    try:
        def count(sql):
            return conn.execute(sql).fetchone()[0]
        return {
            "totalLogins": count("SELECT COUNT(*) FROM audit_log WHERE action = 'Login' AND result = 'Success'"),
            "failedLogins": count("SELECT COUNT(*) FROM audit_log WHERE action = 'Login' AND result = 'Failed'"),
            "securityAlerts": count("SELECT COUNT(*) FROM audit_log WHERE severity = 'High'"),
        }
    finally:
        conn.close()


def admin_audit_rows():
    conn = connect()
    try:
        rows = conn.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT 200").fetchall()
        return [
            {
                "user": r["user_label"],
                "ip": r["ip_address"],
                "action": r["action"],
                "result": r["result"],
                "severity": r["severity"],
                "time": r["created_at"],
                "detail": r["detail"],
            }
            for r in rows
        ]
    finally:
        conn.close()


# ----------------------------------------------------------------------
# ADMIN DASHBOARD DATA (administrator sessions only)
# ----------------------------------------------------------------------

def change_application_status(app_code, status):
    conn = connect()
    try:
        with conn:
            row = conn.execute("SELECT status FROM applications WHERE app_code = ?", (app_code,)).fetchone()
            if not row:
                raise ApiError(404, "Application not found.")
            conn.execute("UPDATE applications SET status = ? WHERE app_code = ?", (status, app_code))
            return row["status"]
    finally:
        conn.close()


def admin_overview():
    conn = connect()
    try:
        today = datetime.now().strftime("%Y-%m-%d")
        days = [(datetime.now().date() - timedelta(days=i)).isoformat() for i in range(13, -1, -1)]
        since = days[0]

        def one(sql, *params):
            return conn.execute(sql, params).fetchone()[0]

        def pairs(sql, *params):
            return {r[0]: r[1] for r in conn.execute(sql, params).fetchall()}

        def per_day(table, extra=""):
            counts = pairs("SELECT substr(created_at, 1, 10), COUNT(*) FROM %s "
                           "WHERE substr(created_at, 1, 10) >= ? %s GROUP BY 1" % (table, extra), since)
            return [counts.get(d, 0) for d in days]

        return {
            "citizens": one("SELECT COUNT(*) FROM authorized_users WHERE is_active = 1"),
            "applications": one("SELECT COUNT(*) FROM applications"),
            "applicationsToday": one("SELECT COUNT(*) FROM applications WHERE substr(created_at, 1, 10) = ?", today),
            "pending": one("SELECT COUNT(*) FROM applications WHERE status IN ('Pending', 'Processing')"),
            "applicationsByStatus": pairs("SELECT status, COUNT(*) FROM applications GROUP BY status"),
            "applicationsByService": pairs("SELECT service, COUNT(*) FROM applications GROUP BY service"),
            "payments": one("SELECT COUNT(*) FROM payments"),
            "paymentsTotal": one("SELECT COALESCE(SUM(amount), 0) FROM payments"),
            "paymentsByMethod": pairs("SELECT method, COALESCE(SUM(amount), 0) FROM payments GROUP BY method"),
            "loginsToday": one("SELECT COUNT(*) FROM audit_log WHERE action = 'Login' AND result = 'Success' "
                               "AND substr(created_at, 1, 10) = ?", today),
            "failedToday": one("SELECT COUNT(*) FROM audit_log WHERE action = 'Login' AND result = 'Failed' "
                               "AND substr(created_at, 1, 10) = ?", today),
            "alerts": one("SELECT COUNT(*) FROM audit_log WHERE severity = 'High'"),
            "events": one("SELECT COUNT(*) FROM audit_log"),
            "series": {
                "days": days,
                "applications": per_day("applications"),
                "payments": per_day("payments"),
                "logins": per_day("audit_log", "AND action = 'Login' AND result = 'Success'"),
            },
        }
    finally:
        conn.close()


def admin_citizens():
    conn = connect()
    try:
        rows = conn.execute("""
            SELECT u.full_name, u.nid_number, u.phone_number, u.is_active, u.created_at,
                   (SELECT COUNT(*) FROM applications a
                     WHERE a.national_id = u.nid_number OR a.applicant_name = u.full_name) AS app_count,
                   (SELECT COUNT(*) FROM payments p WHERE p.payer_nid = u.nid_number) AS pay_count,
                   (SELECT COALESCE(SUM(p.amount), 0) FROM payments p WHERE p.payer_nid = u.nid_number) AS pay_sum,
                   (SELECT MAX(l.created_at) FROM audit_log l
                     WHERE l.user_label = u.full_name AND l.action = 'Login' AND l.result = 'Success') AS last_login
            FROM authorized_users u ORDER BY u.id
        """).fetchall()
        return [
            {
                "name": r["full_name"],
                "nid": mask_nid(r["nid_number"]),
                "phone": mask_nid(r["phone_number"]),
                "active": bool(r["is_active"]),
                "registered": r["created_at"],
                "applications": r["app_count"],
                "payments": r["pay_count"],
                "paid": "%.2f" % r["pay_sum"],
                "lastLogin": r["last_login"] or "",
            }
            for r in rows
        ]
    finally:
        conn.close()


# ----------------------------------------------------------------------
# VALIDATION (the server checks everything again, never trust the browser)
# ----------------------------------------------------------------------

def validate_application(data):
    errors = {}
    service = str(data.get("service", "")).strip()
    name = str(data.get("name", "")).strip()
    nid = str(data.get("nid", "")).strip()
    address = str(data.get("address", "")).strip()

    if service not in SERVICES:
        errors["service"] = "Please select a service."
    if not 3 <= len(name) <= 100:
        errors["name"] = "Enter the applicant name (3 to 100 characters)."
    if not re.fullmatch(r"\d{10}|\d{13}|\d{17}", nid):
        errors["nid"] = "NID must be 10, 13 or 17 digits."
    if not 5 <= len(address) <= 200:
        errors["address"] = "Enter your address (5 to 200 characters)."

    extra, extra_errors = citizen_extras.clean_application(data)
    errors.update(extra_errors)
    clean = {"service": service, "name": name, "nid": nid, "address": address}
    clean.update(extra)
    return clean, errors


def clean_payment_ref(data, method):
    """The code the citizen typed. Card: the 6-digit card code. bKash and Nagad: a 6 to 20 character reference.
    The format is only the first check; the code must still match one the portal issued (see use_payment_ref)."""
    reference = str(data.get("trx", "")).strip().upper()
    if method == "Card":
        if not re.fullmatch(r"[0-9]{6}", reference):
            return reference, "Enter the 6-digit card code you were given."
        return reference, ""
    if not re.fullmatch(r"[A-Z0-9]{6,20}", reference):
        return reference, "Enter the 6 to 20 letter or number reference you were given."
    return reference, ""


def validate_payment_ref(data):
    errors = {}
    method = str(data.get("method", "")).strip()
    amount = None
    if method not in REF_METHODS:
        errors["method"] = "Choose bKash, Nagad or Card."
    try:
        value = Decimal(str(data.get("amount", "")).strip())
        if not value.is_finite() or not Decimal("1") <= value <= Decimal("1000000"):
            errors["amount"] = "Enter an amount between 1 and 1,000,000."
        elif value != value.quantize(Decimal("0.01")):
            errors["amount"] = "Use at most 2 decimal places."
        else:
            amount = float(value)
    except InvalidOperation:
        errors["amount"] = "Enter an amount between 1 and 1,000,000."
    return {"method": method, "amount": amount}, errors


def issue_payment_ref(user_nid, method, amount):
    """Creates a reference for one exact amount. It works once, for this citizen, for 15 minutes."""
    conn = connect()
    try:
        with conn:
            # references that were never used and have expired are removed
            conn.execute("DELETE FROM payment_refs WHERE used_for = '' AND expires_at < ?", (time.time(),))
            for _ in range(20):
                if method == "Card":
                    reference = "".join(secrets.choice("0123456789") for _ in range(6))
                else:
                    reference = "".join(secrets.choice(PAYMENT_REF_CHARS) for _ in range(10))
                    if not (any(c.isdigit() for c in reference) and any(c.isalpha() for c in reference)):
                        continue
                try:
                    conn.execute(
                        "INSERT INTO payment_refs (reference, nid, method, amount, expires_at) VALUES (?, ?, ?, ?, ?)",
                        (reference, user_nid, method, amount, time.time() + PAYMENT_REF_TTL))
                except sqlite3.IntegrityError:
                    continue
                return {"reference": reference, "method": method, "amount": "%.2f" % amount,
                        "validMinutes": PAYMENT_REF_TTL // 60}
    finally:
        conn.close()
    raise ApiError(500, "The payment reference could not be created. Please try again.")


def use_payment_ref(conn, user_nid, method, amount, reference, used_for, field):
    """Marks a reference as used by one payment. Only a reference this citizen got for the same method and
    amount, not used before and not expired, is accepted. Runs inside the caller's transaction."""
    cur = conn.execute(
        "UPDATE payment_refs SET used_for = ? WHERE reference = ? AND nid = ? AND method = ? "
        "AND ABS(amount - ?) < 0.005 AND used_for = '' AND expires_at > ?",
        (used_for, reference, user_nid, method, amount, time.time()))
    if cur.rowcount != 1:
        message = ("This reference or card code is wrong, already used, expired, or was made for another "
                   "amount or method. Get a new one.")
        raise ApiError(400, message, {field: message})


def validate_payment(data):
    errors = {}
    ptype = str(data.get("type", "")).strip()
    reference = str(data.get("reference", "")).strip()
    method = str(data.get("method", "")).strip()
    amount = None

    if ptype not in PAYMENT_TYPES:
        errors["type"] = "Please select a payment type."
    if not re.fullmatch(r"[A-Za-z0-9-]{6,20}", reference):
        errors["reference"] = "6-20 characters (letters, numbers, hyphen)."
    if method not in PAYMENT_METHODS:
        errors["method"] = "Please select a payment method."

    try:
        value = Decimal(str(data.get("amount", "")).strip())
        if not value.is_finite() or not Decimal("0") < value <= Decimal("1000000"):
            errors["amount"] = "Enter an amount between 1 and 1,000,000."
        elif value != value.quantize(Decimal("0.01")):
            errors["amount"] = "Use at most 2 decimal places."
        else:
            amount = float(value)
    except InvalidOperation:
        errors["amount"] = "Enter an amount between 1 and 1,000,000."

    trx = ""
    if method in REF_METHODS:
        trx, trx_error = clean_payment_ref(data, method)
        if trx_error:
            errors["trx"] = trx_error
    return {"type": ptype, "reference": reference, "method": method, "amount": amount, "trx": trx}, errors


# ----------------------------------------------------------------------
# WEB SERVER
# ----------------------------------------------------------------------

def log(message):
    print("[%s] %s" % (datetime.now().strftime("%H:%M:%S"), message), flush=True)


class ApiError(Exception):
    def __init__(self, status, message, errors=None):
        Exception.__init__(self, message)
        self.status = status
        self.message = message
        self.errors = errors or {}


class FileResponse:
    """A file the browser saves (a PDF), sent instead of JSON."""
    def __init__(self, body, filename, content_type="application/pdf"):
        self.body = body
        self.filename = filename
        self.content_type = content_type


# only these folders / file types are ever sent to the browser
# (so govshield.db and server.py can never be downloaded)
PUBLIC_DIRS = {"css", "js"}
CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
}
LOCAL_ORIGIN = re.compile(r"^http://(localhost|127\.0\.0\.1)(:\d+)?$")


class Handler(BaseHTTPRequestHandler):
    server_version = "GovShield"

    def log_message(self, fmt, *args):      # silence the default log, we print our own
        pass

    # ---------- helpers ----------

    def _headers(self, status, content_type, length, extra=()):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cache-Control", "no-store")
        origin = self.headers.get("Origin", "")
        if LOCAL_ORIGIN.match(origin):      # lets VS Code Live Server talk to this server
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        for name, value in extra:
            self.send_header(name, value)
        self.end_headers()

    def _json(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self._headers(status, "application/json; charset=utf-8", len(body))
        self.wfile.write(body)

    def _file(self, status, payload):
        disposition = 'attachment; filename="%s"' % payload.filename
        self._headers(status, payload.content_type, len(payload.body), [("Content-Disposition", disposition)])
        self.wfile.write(payload.body)

    def _read_json(self):
        if not self.headers.get("Content-Type", "").lower().startswith("application/json"):
            raise ApiError(415, "Content-Type must be application/json.")
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise ApiError(400, "Bad Content-Length.")
        if length <= 0:
            raise ApiError(400, "Empty request.")
        if length > MAX_BODY:
            raise ApiError(413, "Request is too large.")
        try:
            data = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise ApiError(400, "Invalid JSON.")
        if not isinstance(data, dict):
            raise ApiError(400, "A JSON object is expected.")
        return data

    # ---------- API ----------

    def _api(self, method, path):
        if path == "/api/health":
            if method != "GET":
                raise ApiError(405, "Method not allowed.")
            return 200, {"ok": True}

        if path == "/api/login":
            if method != "POST":
                raise ApiError(405, "Method not allowed.")
            data = self._read_json()
            nid = str(data.get("nid", "")).strip()
            password = str(data.get("password", ""))
            if not re.fullmatch(r"[0-9]{10}", nid):
                raise ApiError(400, "National ID must contain exactly 10 digits.")
            if not password or len(password) > 256:
                raise ApiError(400, "Enter your password.")
            user = authenticate_user(nid, password)
            if not user:
                self.audit_user = "NID " + mask_nid(nid)          # audit log only
                raise ApiError(401, "Invalid National ID or password, or account not authorized.")
            if user["approval"] == "pending":
                self.audit_user = "NID " + mask_nid(nid)
                raise ApiError(403, "Your account is waiting for approval from an administrator. Please try again later.")
            if user["approval"] == "rejected":
                self.audit_user = "NID " + mask_nid(nid)
                raise ApiError(403, "This registration was not approved. Please contact the office.")
            if not user["active"]:
                self.audit_user = "NID " + mask_nid(nid)
                raise ApiError(401, "Invalid National ID or password, or account not authorized.")
            token = create_session("citizen", user["id"])
            self.audit_user = user["name"]                        # audit log only
            log("AUTHENTICATED authorized demo account %s" % user["nid"])
            return 200, {"token": token, "user": {"name": user["name"], "nid": user["nid"]}}

        # sign-up with a phone code, and the profile photo (citizen_extras.py)
        if path in ("/api/register/code", "/api/register/verify", "/api/me/photo", "/api/me/profile"):
            return citizen_extras.handle(sys.modules[__name__], self, method, path)

        if path == "/api/register":
            if method != "POST":
                raise ApiError(405, "Method not allowed.")
            if sms_gateway.otp_required(sys.modules[__name__]):
                raise ApiError(403, "Phone verification is on. Please use the verification step to register.")
            if not register_rate_ok(self.client_address[0]):
                raise ApiError(429, "Too many registration attempts. Please wait a few minutes and try again.")
            data = self._read_json()
            clean, errors = validate_registration(data)
            if errors:
                raise ApiError(400, "Please correct the highlighted fields.", errors)
            register_account(clean)
            log("REGISTERED new account for NID %s" % mask_nid(clean["nid"]))
            return 201, {"ok": True, "message": citizen_extras.APPROVAL_MESSAGE}

        if path == "/api/logout":
            if method != "POST":
                raise ApiError(405, "Method not allowed.")
            header = self.headers.get("Authorization", "")
            token = header[7:].strip() if header.startswith("Bearer ") else ""
            end_session(token)
            return 200, {"ok": True}

        if path == "/api/me":
            if method != "GET":
                raise ApiError(405, "Method not allowed.")
            user = session_user(self)
            if not user:
                raise ApiError(401, "Please log in.")
            return 200, {"user": {"name": user["name"], "nid": user["nid"]}}

        # Administrator routes use their own login page, accounts and sessions.
        if path == "/api/admin/login":
            if method != "POST":
                raise ApiError(405, "Method not allowed.")
            data = self._read_json()
            username = str(data.get("username", "")).strip()[:64]
            password = str(data.get("password", ""))
            if not username or not password or len(password) > 256:
                self.audit_user = "Admin " + (username or "(blank)")
                raise ApiError(400, "Enter the administrator username and password.")
            admin = authenticate_admin(username, password)
            if not admin:
                self.audit_user = "Admin " + username
                raise ApiError(401, "Invalid administrator username or password.")
            token = create_session("admin", admin["id"])
            self.audit_user = admin["name"]
            log("ADMIN LOGIN %s" % admin["username"])
            return 200, {"token": token, "admin": {"name": admin["name"], "username": admin["username"]}}

        if path == "/api/admin/logout":
            if method != "POST":
                raise ApiError(405, "Method not allowed.")
            admin = admin_session_user(self)
            if admin:
                self.audit_user = admin["name"]
            header = self.headers.get("Authorization", "")
            end_session(header[7:].strip() if header.startswith("Bearer ") else "")
            return 200, {"ok": True}

        if path == "/api/admin/me":
            if method != "GET":
                raise ApiError(405, "Method not allowed.")
            admin = admin_session_user(self)
            if not admin:
                raise ApiError(401, "Please log in as an administrator.")
            return 200, {"admin": {"name": admin["name"], "username": admin["username"]}}

        if path == "/api/admin/me/photo":
            admin = admin_session_user(self)
            if not admin:
                raise ApiError(401, "Please log in as an administrator.")
            self.audit_user = admin["name"]
            return citizen_extras.admin_photo(sys.modules[__name__], self, method, admin)

        if path.startswith("/api/admin/"):
            admin = admin_session_user(self)
            if not admin:
                raise ApiError(401, "Please log in as an administrator.")
            self.audit_user = admin["name"]
            return self._admin_api(method, path)

        # All portal data endpoints require a valid server-issued session.
        user = session_user(self)
        if not user:
            raise ApiError(401, "Please log in to access the portal.")

        if path == "/api/activity":
            # citizen actions the browser reports itself (track page, document download)
            if method != "POST":
                raise ApiError(405, "Method not allowed.")
            data = self._read_json()
            action = str(data.get("action", "")).strip()
            detail = " ".join(str(data.get("detail", "")).split())[:120]
            if action not in ACTIVITY_ACTIONS:
                raise ApiError(400, "Unknown activity.")
            record_audit(user["name"], self.client_address[0], action, "Success", "Low", detail)
            return 201, {"ok": True}

        if path == "/api/service-fees":
            if method != "GET":
                raise ApiError(405, "Method not allowed.")
            return 200, service_fees_json()

        invoice = re.fullmatch(r"/api/applications/(APP-\d+)/invoice", path)
        if invoice:
            if method != "GET":
                raise ApiError(405, "Method not allowed.")
            data = application_invoice(invoice.group(1), user["id"])
            if not data:
                raise ApiError(404, "Invoice not found. An invoice is available after the service fee is paid.")
            return 200, data

        invoice_pdf_route = re.fullmatch(r"/api/applications/(APP-\d+)/invoice\.pdf", path)
        if invoice_pdf_route:
            if method != "GET":
                raise ApiError(405, "Method not allowed.")
            data = application_invoice(invoice_pdf_route.group(1), user["id"])
            if not data:
                raise ApiError(404, "Invoice not found. An invoice is available after the service fee is paid.")
            return 200, FileResponse(pdf_document.invoice_pdf(data), "invoice-%s.pdf" % data["invoiceNo"])

        document_pdf_route = re.fullmatch(r"/api/applications/(APP-\d+)/document\.pdf", path)
        if document_pdf_route:
            if method != "GET":
                raise ApiError(405, "Method not allowed.")
            data = application_document(document_pdf_route.group(1), user["id"])
            if not data:
                raise ApiError(404, "This document is available after the application is approved.")
            return 200, FileResponse(pdf_document.approved_pdf(data), "approved-%s.pdf" % data["reference"])

        if path == "/api/applications":
            if method == "GET":
                return 200, citizen_applications(user["id"])
            if method != "POST":
                raise ApiError(405, "Method not allowed.")
            data = self._read_json()
            clean, errors = validate_application(data)
            fee_method = str(data.get("payment_method", "")).strip()
            if fee_method not in PAYMENT_METHODS:
                errors["payment_method"] = "Choose how you want to pay the service fee."
            fee_trx = ""
            if fee_method in REF_METHODS:
                fee_trx, trx_error = clean_payment_ref(data, fee_method)
                if trx_error:
                    errors["payment_method"] = trx_error
            if errors:
                raise ApiError(400, "Please correct the highlighted fields.", errors)
            if not citizen_extras.user_has_photo(sys.modules[__name__], user["id"]):
                raise ApiError(400, "Please upload your photo in your profile first.",
                               {"photo": "Upload your photo in your profile first."})
            clean["user_id"] = user["id"]
            # the fee comes from the server's table; any amount sent by the browser is ignored
            payment = {"amount": float(SERVICE_FEES[clean["service"]]), "method": fee_method, "payer_nid": user["nid"],
                       "trx": fee_trx}
            app = create_application(clean, payment)
            log("SAVED application %s | %s | %s | NID %s" % (app["id"], app["service"], app["name"], app["nid"]))
            self.audit_detail = "%s - %s" % (app["id"], app["service"])
            return 201, app

        receipt = re.fullmatch(r"/api/payments/(TXN-\d+)/receipt", path)
        if receipt:
            if method != "GET":
                raise ApiError(405, "Method not allowed.")
            data = payment_receipt(receipt.group(1), user["nid"], user["name"])
            if not data:
                raise ApiError(404, "Receipt not found.")
            return 200, data

        receipt_pdf_route = re.fullmatch(r"/api/payments/(TXN-\d+)/receipt\.pdf", path)
        if receipt_pdf_route:
            if method != "GET":
                raise ApiError(405, "Method not allowed.")
            data = payment_receipt(receipt_pdf_route.group(1), user["nid"], user["name"])
            if not data:
                raise ApiError(404, "Receipt not found.")
            return 200, FileResponse(pdf_document.receipt_pdf(data), "money-receipt-%s.pdf" % data["receiptNo"])

        if path == "/api/payment-refs":
            if method != "POST":
                raise ApiError(405, "Method not allowed.")
            data = self._read_json()
            clean, errors = validate_payment_ref(data)
            if errors:
                raise ApiError(400, "Please correct the highlighted fields.", errors)
            return 201, issue_payment_ref(user["nid"], clean["method"], clean["amount"])

        if path == "/api/payments":
            if method == "GET":
                return 200, citizen_payments(user["nid"])
            if method != "POST":
                raise ApiError(405, "Method not allowed.")
            data = self._read_json()
            clean, errors = validate_payment(data)
            if errors:
                raise ApiError(400, "Please correct the highlighted fields.", errors)
            clean["payer_nid"] = user["nid"]
            pay = create_payment(clean)
            log("SAVED payment %s | %s | BDT %s | %s" % (pay["id"], pay["type"], pay["amount"], pay["method"]))
            self.audit_detail = "%s - %s - BDT %s" % (pay["id"], pay["type"], pay["amount"])
            return 201, pay

        if path == "/api/wallet":
            if method != "GET":
                raise ApiError(405, "Method not allowed.")
            return 200, wallet_json(user["nid"])

        if path == "/api/wallet/topup":
            if method != "POST":
                raise ApiError(405, "Method not allowed.")
            data = self._read_json()
            clean, errors = validate_topup(data)
            if errors:
                raise ApiError(400, "Please correct the highlighted fields.", errors)
            result = wallet_topup(user["nid"], clean)
            log("WALLET top-up BDT %s | %s | NID %s" % (clean["amount"], clean["method"], mask_nid(user["nid"])))
            self.audit_detail = "BDT %s by %s" % (clean["amount"], clean["method"])
            return 201, result

        raise ApiError(404, "Not found.")

    def _admin_api(self, method, path):
        """Admin dashboard routes. The caller has already been checked for an administrator session."""
        if path.startswith("/api/admin/mgmt/"):
            # administrator management lives in its own module (admin_mgmt.py)
            from admin_mgmt import handle as admin_mgmt_handle
            return admin_mgmt_handle(sys.modules[__name__], self, method, path)
        readers = {
            "/api/admin/summary": admin_summary,
            "/api/admin/audit": admin_audit_rows,
            "/api/admin/overview": admin_overview,
            "/api/admin/applications": list_applications,
            "/api/admin/payments": list_payments,
            "/api/admin/citizens": admin_citizens,
        }
        if path in readers:
            if method != "GET":
                raise ApiError(405, "Method not allowed.")
            return 200, readers[path]()

        pay_match = re.fullmatch(r"/api/admin/payments/(TXN-\d+)", path)
        if pay_match:
            if method != "GET":
                raise ApiError(405, "Method not allowed.")
            data = payment_admin_detail(pay_match.group(1))
            if not data:
                raise ApiError(404, "Payment not found.")
            return 200, data

        doc_match = re.fullmatch(r"/api/admin/payments/(TXN-\d+)/document", path)
        if doc_match:
            if method != "GET":
                raise ApiError(405, "Method not allowed.")
            data = admin_payment_document(doc_match.group(1))
            if not data:
                raise ApiError(404, "Payment not found.")
            return 200, data

        document_pdf = re.fullmatch(r"/api/admin/payments/(TXN-\d+)/document\.pdf", path)
        if document_pdf:
            if method != "GET":
                raise ApiError(405, "Method not allowed.")
            data = admin_payment_document(document_pdf.group(1))
            if not data:
                raise ApiError(404, "Payment not found.")
            name = ("invoice-%s.pdf" % data["invoiceNo"]) if data["kind"] == "invoice" else ("money-receipt-%s.pdf" % data["receiptNo"])
            return 200, FileResponse(pdf_document.document_pdf(data), name)

        review_match = re.fullmatch(r"/api/admin/payments/(TXN-\d+)/review", path)
        if review_match:
            if method != "POST":
                raise ApiError(405, "Method not allowed.")
            data = self._read_json()
            decision = str(data.get("decision", "")).strip()
            note = str(data.get("note", "")).strip()
            if decision not in ("Verified", "Flagged"):
                raise ApiError(400, "Please choose a valid review.", {"decision": "Choose Verified or Flagged."})
            if len(note) > 300:
                raise ApiError(400, "The note is too long.", {"note": "Keep the note under 300 characters."})
            if decision == "Flagged" and not note:
                raise ApiError(400, "A note is required when flagging.", {"note": "Write why this payment is flagged."})
            actor = (admin_session_user(self) or {}).get("name", "Administrator")
            txn = review_match.group(1)
            old = review_payment(txn, decision, note, actor)
            record_audit(actor, self.client_address[0], "Review", "Success",
                         "Medium" if decision == "Flagged" else "Low", "%s - %s -> %s" % (txn, old, decision))
            return 200, {"ok": True, "id": txn, "reviewStatus": decision}

        note_match = re.fullmatch(r"/api/admin/applications/(APP-\d+)/notes", path)
        if note_match:
            app_code = note_match.group(1)
            if method == "GET":
                return 200, application_notes(app_code)
            if method != "POST":
                raise ApiError(405, "Method not allowed.")
            data = self._read_json()
            note = str(data.get("note", "")).strip()
            if not note or len(note) > 500:
                raise ApiError(400, "Please write a note (up to 500 characters).", {"note": "Write a note (up to 500 characters)."})
            actor = (admin_session_user(self) or {}).get("name", "Administrator")
            added = add_application_note(app_code, note, actor)
            record_audit(actor, self.client_address[0], "Note", "Success", "Low", app_code)
            return 201, added

        match = re.fullmatch(r"/api/admin/applications/(APP-\d+)/status", path)
        if match:
            if method != "POST":
                raise ApiError(405, "Method not allowed.")
            data = self._read_json()
            status = str(data.get("status", "")).strip()
            if status not in APP_STATUSES:
                raise ApiError(400, "Please choose a valid status.", {"status": "Choose a valid status."})
            app_code = match.group(1)
            old_status = change_application_status(app_code, status)
            record_audit(self.audit_user or "Administrator", self.client_address[0], "Status", "Success", "Low",
                         "%s - %s -> %s" % (app_code, old_status, status))
            return 200, {"ok": True, "id": app_code, "status": status}

        raise ApiError(404, "Not found.")

    def _handle_api(self, method, path):
        status = 500
        self.audit_user = None
        self.audit_detail = ""
        try:
            who = session_user(self)            # the logged-in user, if any (audit log only)
            self.audit_user = who["name"] if who else None
            status, payload = self._api(method, path)
            if isinstance(payload, FileResponse):
                self._file(status, payload)
            else:
                self._json(status, payload)
        except ApiError as e:
            status = e.status
            if e.status == 400 and e.errors:
                log("REJECTED %s %s | %s" % (method, path, ", ".join(sorted(e.errors))))
            self._json(e.status, {"error": e.message, "errors": e.errors})
        except Exception:
            traceback.print_exc()
            self._json(500, {"error": "Server error."})
        finally:
            self._audit(method, path, status)

    def _audit(self, method, path, status):
        """Adds one row to the admin audit log for each important POST action."""
        action = AUDIT_ACTIONS.get(path)
        if method != "POST" or not action:
            return
        try:
            if status < 300:
                result, severity = "Success", "Low"
            elif status == 429:
                result, severity = "Blocked", "High"
            else:
                result, severity = "Failed", ("Medium" if action in ("Login", "Admin login") else "Low")
            ip = self.client_address[0]
            if action in ("Login", "Admin login") and result == "Failed" and count_recent_login_failures(ip, action) >= 4:
                severity = "High"               # 5th failed login from this address in 10 minutes
            record_audit(self.audit_user or "Unknown user", ip, action, result, severity, self.audit_detail)
        except Exception:
            traceback.print_exc()               # logging must never break the portal

    # ---------- static files ----------

    def _static(self, path):
        path = unquote(path)
        if path in ("/", "/index.html"):
            relative = "index.html"
        elif path in ("/admin", "/admin.html"):
            relative = "admin.html"
        else:
            relative = path.lstrip("/")
            if relative.split("/")[0] not in PUBLIC_DIRS:
                return self._not_found()
        try:
            full = os.path.normpath(os.path.join(BASE_DIR, relative))
            inside = os.path.commonpath([full, BASE_DIR]) == BASE_DIR
        except ValueError:
            inside = False
        extension = os.path.splitext(full)[1].lower() if inside else ""
        if not inside or extension not in CONTENT_TYPES or not os.path.isfile(full):
            return self._not_found()
        with open(full, "rb") as f:
            body = f.read()
        self._headers(200, CONTENT_TYPES[extension], len(body))
        self.wfile.write(body)

    def _not_found(self):
        body = b"Not found"
        self._headers(404, "text/plain; charset=utf-8", len(body))
        self.wfile.write(body)

    # ---------- HTTP methods ----------

    def do_OPTIONS(self):
        self._headers(204, "text/plain", 0)

    def do_GET(self):
        path = urlparse(self.path).path
        if path.startswith("/api/"):
            self._handle_api("GET", path)
        else:
            self._static(path)

    def do_POST(self):
        path = urlparse(self.path).path
        if path.startswith("/api/"):
            self._handle_api("POST", path)
        else:
            self._not_found()


# ----------------------------------------------------------------------
# TERMINAL DATABASE COMMANDS
# ----------------------------------------------------------------------

def print_table(headers, rows):
    def cell(value):
        text = "" if value is None else str(value).replace("\n", " ")
        return text if len(text) <= 40 else text[:37] + "..."

    data = [[cell(v) for v in row] for row in rows]
    widths = [len(h) for h in headers]
    for row in data:
        for i, value in enumerate(row):
            widths[i] = max(widths[i], len(value))

    def line(values):
        return " | ".join(v.ljust(widths[i]) for i, v in enumerate(values))

    print(line(headers))
    print("-+-".join("-" * w for w in widths))
    for row in data:
        print(line(row))
    print("(%d row%s)" % (len(data), "" if len(data) == 1 else "s"))


def run_query(query):
    """Run a read-only query and print the result as a table."""
    init_db()
    conn = connect(read_only=True)
    try:
        cur = conn.execute(query)
        if cur.description is None:
            print("Done.")
        else:
            print_table([d[0] for d in cur.description], [tuple(r) for r in cur.fetchall()])
    except sqlite3.Error as e:
        print("SQL error: %s" % e)
        if "readonly" in str(e).lower():
            print("(the terminal is read-only, use it to look at data, not change it)")
    finally:
        conn.close()


def show_tables(which="all"):
    which = which.strip().lower() or "all"
    if which not in ("all", "applications", "payments"):
        print("Use:  show   |   show applications   |   show payments")
        return
    if which in ("all", "applications"):
        print("\nAPPLICATIONS")
        run_query("SELECT id, app_code, service, applicant_name, national_id, address, status, created_at "
                  "FROM applications ORDER BY id")
    if which in ("all", "payments"):
        print("\nPAYMENTS")
        run_query("SELECT id, txn_code, payment_type, reference_no, amount, method, status, created_at "
                  "FROM payments ORDER BY id")
    print()


HELP = """
Commands:
  show                      show applications and payments
  show applications         show only applications
  show payments             show only payments
  sql <query>               run a read-only SQL query, for example:
                              sql SELECT * FROM payments WHERE amount > 1000
                              sql SELECT status, COUNT(*) FROM applications GROUP BY status
  tables                    show the table structure
  help                      show this list
  quit                      stop the server
"""


def prompt_loop(httpd):
    print("Type  help  for database commands.  Press Ctrl+C or type  quit  to stop.\n")
    while True:
        try:
            line = input("govshield> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if not line:
            continue
        command, _, rest = line.partition(" ")
        command = command.lower()
        if command in ("quit", "exit", "stop"):
            return
        elif command == "help":
            print(HELP)
        elif command == "show":
            show_tables(rest)
        elif command == "sql":
            if rest.strip():
                run_query(rest)
            else:
                print("Usage:  sql SELECT * FROM payments")
        elif command == "tables":
            run_query("SELECT name AS table_name, sql AS structure FROM sqlite_master WHERE type = 'table' "
                      "AND name NOT LIKE 'sqlite_%'")
        else:
            print("Unknown command. Type  help  to see the list.")


def start_server(host, port):
    init_db()
    try:
        httpd = ThreadingHTTPServer((host, port), Handler)
    except OSError as e:
        print("Could not start on port %d: %s" % (port, e))
        print("Another program may be using it. Try:  python server.py --port %d" % (port + 1))
        sys.exit(1)

    print("=" * 60)
    print(" GovShield server is running")
    print("   Portal   : http://localhost:%d" % port)
    print("   Database : %s" % DB_PATH)
    print("=" * 60)

    if sys.stdin is not None and sys.stdin.isatty():
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            prompt_loop(httpd)
        finally:
            httpd.shutdown()
            httpd.server_close()
    else:
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            httpd.server_close()
    print("Server stopped.")


def main():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")    # stops Windows consoles crashing on Bengali text
        except Exception:
            pass

    parser = argparse.ArgumentParser(description="GovShield portal server and database")
    parser.add_argument("command", nargs="?", default="run", choices=["run", "show", "sql", "reset"],
                        help="run (default) | show [applications|payments] | sql \"QUERY\" | reset")
    parser.add_argument("args", nargs="*", help="extra words for show / sql")
    parser.add_argument("--port", type=int, default=8000, help="port number (default 8000)")
    parser.add_argument("--host", default="127.0.0.1", help="address to listen on (default 127.0.0.1, this computer only)")
    options = parser.parse_args()

    if options.command == "run":
        start_server(options.host, options.port)
    elif options.command == "show":
        init_db()
        show_tables(" ".join(options.args))
    elif options.command == "sql":
        if not options.args:
            print('Usage:  python server.py sql "SELECT * FROM payments"')
            sys.exit(1)
        run_query(" ".join(options.args))
    elif options.command == "reset":
        answer = input("This deletes ALL applications and payments. Type YES to continue: ")
        if answer.strip() == "YES":
            reset_db()
            print("Database reset. Demo applications restored.")
        else:
            print("Cancelled. Nothing was deleted.")


if __name__ == "__main__":
    main()
