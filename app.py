import os
import re
from datetime import date, datetime
from functools import wraps

from dotenv import load_dotenv
from flask import Flask, jsonify, request, session, send_from_directory
from flask_cors import CORS
from werkzeug.security import generate_password_hash, check_password_hash
import mysql.connector

from db import query

load_dotenv()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FRONTEND_DIR = os.path.join(BASE_DIR, "frontend")   # put index.html, style.css, main.js here

app = Flask(__name__, static_folder=FRONTEND_DIR, static_url_path="")
app.secret_key = os.getenv("SECRET_KEY", "dev-secret-change-me")
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")
CORS(app, supports_credentials=True)

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# ---------------------------------------------------------------- helpers
def err(msg, code=400):
    return jsonify({"error": msg}), code


def login_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        if "user_id" not in session:
            return err("Login required", 401)
        return fn(*a, **kw)
    return wrapper


def admin_required(fn):
    @wraps(fn)
    @login_required
    def wrapper(*a, **kw):
        if session.get("role") != "admin":
            return err("Admin access required", 403)
        return fn(*a, **kw)
    return wrapper


def owns_booking(booking_id):
    """Return the booking row if current user may access it, else None."""
    b = query("SELECT * FROM bookings WHERE id=%s", (booking_id,), "one")
    if b and (session.get("role") == "admin" or b["user_id"] == session["user_id"]):
        return b
    return None


# ---------------------------------------------------------------- pages
@app.route("/")
def index():
    return send_from_directory(FRONTEND_DIR, "index.html")


# ---------------------------------------------------------------- auth
@app.post("/api/auth/register")
def register():
    d = request.get_json(silent=True) or {}
    name, email = (d.get("name") or "").strip(), (d.get("email") or "").strip().lower()
    password, phone = d.get("password") or "", (d.get("phone") or "").strip()

    if not name or not EMAIL_RE.match(email):
        return err("Valid name and email are required")
    if len(password) < 6:
        return err("Password must be at least 6 characters")

    try:
        uid, _ = query(
            "INSERT INTO users (name,email,phone,password_hash) VALUES (%s,%s,%s,%s)",
            (name, email, phone, generate_password_hash(password)), None)
    except mysql.connector.IntegrityError:
        return err("Email already registered", 409)

    session.update(user_id=uid, role="user")
    return jsonify({"id": uid, "name": name, "email": email, "role": "user"}), 201


@app.post("/api/auth/login")
def login():
    d = request.get_json(silent=True) or {}
    email, password = (d.get("email") or "").strip().lower(), d.get("password") or ""
    u = query("SELECT * FROM users WHERE email=%s", (email,), "one")
    if not u or not check_password_hash(u["password_hash"], password):
        return err("Invalid email or password", 401)
    session.update(user_id=u["id"], role=u["role"])
    return jsonify({"id": u["id"], "name": u["name"], "email": u["email"], "role": u["role"]})


@app.post("/api/auth/logout")
def logout():
    session.clear()
    return jsonify({"message": "Logged out"})


@app.get("/api/auth/me")
@login_required
def me():
    u = query("SELECT id,name,email,phone,role FROM users WHERE id=%s", (session["user_id"],), "one")
    return jsonify(u)


# ---------------------------------------------------------------- services
@app.get("/api/services")
def list_services():
    q = (request.args.get("q") or "").strip()
    cat = (request.args.get("category") or "").strip()
    sql, params = "SELECT * FROM services WHERE is_active=1", []
    if q:
        sql += " AND (name LIKE %s OR description LIKE %s OR category LIKE %s)"
        params += [f"%{q}%"] * 3          # works with the header search box
    if cat:
        sql += " AND category=%s"
        params.append(cat)
    return jsonify(query(sql + " ORDER BY category, name", params))


@app.get("/api/services/<int:sid>")
def get_service(sid):
    s = query("SELECT * FROM services WHERE id=%s AND is_active=1", (sid,), "one")
    return jsonify(s) if s else err("Service not found", 404)


@app.post("/api/services")
@admin_required
def add_service():
    d = request.get_json(silent=True) or {}
    if not d.get("name") or not d.get("category"):
        return err("name and category are required")
    sid, _ = query(
        "INSERT INTO services (name,category,description,price,image_url) VALUES (%s,%s,%s,%s,%s)",
        (d["name"], d["category"], d.get("description"), d.get("price", 0), d.get("image_url")), None)
    return jsonify({"id": sid}), 201


@app.put("/api/services/<int:sid>")
@admin_required
def update_service(sid):
    d = request.get_json(silent=True) or {}
    fields = [f for f in ("name", "category", "description", "price", "image_url", "is_active") if f in d]
    if not fields:
        return err("Nothing to update")
    sql = "UPDATE services SET " + ",".join(f"{f}=%s" for f in fields) + " WHERE id=%s"
    _, n = query(sql, [d[f] for f in fields] + [sid], None)
    return jsonify({"updated": n})


@app.delete("/api/services/<int:sid>")
@admin_required
def delete_service(sid):
    query("UPDATE services SET is_active=0 WHERE id=%s", (sid,), None)   # soft delete keeps booking history
    return jsonify({"message": "Service removed"})


# ---------------------------------------------------------------- bookings
@app.post("/api/bookings")
@login_required
def create_booking():
    d = request.get_json(silent=True) or {}
    try:
        event_date = datetime.strptime(d.get("event_date", ""), "%Y-%m-%d").date()
    except ValueError:
        return err("event_date must be YYYY-MM-DD")
    if event_date < date.today():
        return err("event_date must be in the future")

    service_id = d.get("service_id")
    if service_id:
        if not query("SELECT id FROM services WHERE id=%s AND is_active=1", (service_id,), "one"):
            return err("Service not found", 404)
        clash = query(
            "SELECT id FROM bookings WHERE service_id=%s AND event_date=%s "
            "AND status IN ('pending','confirmed')", (service_id, event_date), "one")
        if clash:
            return err("This service is already booked on that date", 409)

    bid, _ = query(
        "INSERT INTO bookings (user_id,service_id,event_date,venue,guest_count,budget,notes) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s)",
        (session["user_id"], service_id, event_date, d.get("venue"),
         d.get("guest_count", 0), d.get("budget", 0), d.get("notes")), None)
    return jsonify({"id": bid, "status": "pending"}), 201


@app.get("/api/bookings")
@login_required
def list_bookings():
    base = ("SELECT b.*, s.name AS service_name, u.name AS user_name FROM bookings b "
            "LEFT JOIN services s ON s.id=b.service_id JOIN users u ON u.id=b.user_id ")
    if session["role"] == "admin":
        rows = query(base + "ORDER BY b.event_date")
    else:
        rows = query(base + "WHERE b.user_id=%s ORDER BY b.event_date", (session["user_id"],))
    return jsonify(rows)


@app.get("/api/bookings/<int:bid>")
@login_required
def get_booking(bid):
    b = owns_booking(bid)
    return jsonify(b) if b else err("Booking not found", 404)


@app.put("/api/bookings/<int:bid>/status")
@admin_required
def set_status(bid):
    status = (request.get_json(silent=True) or {}).get("status")
    if status not in ("pending", "confirmed", "cancelled", "completed"):
        return err("Invalid status")
    query("UPDATE bookings SET status=%s WHERE id=%s", (status, bid), None)
    return jsonify({"id": bid, "status": status})


@app.post("/api/bookings/<int:bid>/cancel")
@login_required
def cancel_booking(bid):
    b = owns_booking(bid)
    if not b:
        return err("Booking not found", 404)
    if b["status"] in ("completed", "cancelled"):
        return err(f"Booking already {b['status']}")
    query("UPDATE bookings SET status='cancelled' WHERE id=%s", (bid,), None)
    return jsonify({"id": bid, "status": "cancelled"})


# ---------------------------------------------------------------- guests
@app.get("/api/bookings/<int:bid>/guests")
@login_required
def list_guests(bid):
    if not owns_booking(bid):
        return err("Booking not found", 404)
    return jsonify(query("SELECT * FROM guests WHERE booking_id=%s ORDER BY name", (bid,)))


@app.post("/api/bookings/<int:bid>/guests")
@login_required
def add_guest(bid):
    if not owns_booking(bid):
        return err("Booking not found", 404)
    d = request.get_json(silent=True) or {}
    if not (d.get("name") or "").strip():
        return err("Guest name is required")
    gid, _ = query("INSERT INTO guests (booking_id,name,phone,email) VALUES (%s,%s,%s,%s)",
                   (bid, d["name"].strip(), d.get("phone"), d.get("email")), None)
    return jsonify({"id": gid}), 201


@app.put("/api/guests/<int:gid>")
@login_required
def update_guest(gid):
    g = query("SELECT * FROM guests WHERE id=%s", (gid,), "one")
    if not g or not owns_booking(g["booking_id"]):
        return err("Guest not found", 404)
    d = request.get_json(silent=True) or {}
    fields = [f for f in ("name", "phone", "email", "rsvp") if f in d]
    if "rsvp" in d and d["rsvp"] not in ("pending", "accepted", "declined"):
        return err("Invalid rsvp")
    if not fields:
        return err("Nothing to update")
    query("UPDATE guests SET " + ",".join(f"{f}=%s" for f in fields) + " WHERE id=%s",
          [d[f] for f in fields] + [gid], None)
    return jsonify({"message": "Guest updated"})


@app.delete("/api/guests/<int:gid>")
@login_required
def delete_guest(gid):
    g = query("SELECT * FROM guests WHERE id=%s", (gid,), "one")
    if not g or not owns_booking(g["booking_id"]):
        return err("Guest not found", 404)
    query("DELETE FROM guests WHERE id=%s", (gid,), None)
    return jsonify({"message": "Guest deleted"})


# ---------------------------------------------------------------- contact
@app.post("/api/contact")
def contact():
    d = request.get_json(silent=True) or {}
    name, email, msg = (d.get("name") or "").strip(), (d.get("email") or "").strip(), (d.get("message") or "").strip()
    if not name or not EMAIL_RE.match(email) or not msg:
        return err("name, valid email and message are required")
    query("INSERT INTO contact_messages (name,email,message) VALUES (%s,%s,%s)", (name, email, msg), None)
    return jsonify({"message": "Thank you! We will contact you soon."}), 201


@app.get("/api/contact")
@admin_required
def list_contact():
    return jsonify(query("SELECT * FROM contact_messages ORDER BY created_at DESC"))


# ---------------------------------------------------------------- errors
@app.errorhandler(404)
def nf(_):
    return err("Not found", 404)


@app.errorhandler(500)
def ise(_):
    return err("Internal server error", 500)


if __name__ == "__main__":
    app.run(debug=True, port=5000)
