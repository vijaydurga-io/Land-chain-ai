import os, sqlite3, hashlib, json, uuid, secrets
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path

import qrcode
from flask import Flask, render_template, request, redirect, url_for, session, flash, abort, send_from_directory
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

try:
    import numpy as np
    from sklearn.ensemble import IsolationForest
except Exception:
    np = None
    IsolationForest = None

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
UPLOAD_DIR = BASE_DIR / "uploads"
QR_DIR = BASE_DIR / "static" / "qr"
for folder in (DATA_DIR, UPLOAD_DIR, QR_DIR):
    folder.mkdir(parents=True, exist_ok=True)

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "local-development-secret-change-before-deployment")
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024
app.config["UPLOAD_FOLDER"] = str(UPLOAD_DIR)
ALLOWED_EXTENSIONS = {"pdf", "png", "jpg", "jpeg"}

DB_PATH = DATA_DIR / "land_registry.db"
# Plain-SQL snapshot of the database. It is refreshed on every startup and used
# to restore all saved users/lands if land_registry.db is missing.
SEED_PATH = DATA_DIR / "seed_data.sql"


def save_snapshot():
    """Write the current database contents to data/seed_data.sql."""
    if not DB_PATH.exists():
        return
    con = sqlite3.connect(DB_PATH)
    try:
        dump = "\n".join(con.iterdump())
    finally:
        con.close()
    SEED_PATH.write_text(dump + "\n", encoding="utf-8")


def restore_snapshot_if_needed():
    """Recreate the database from the saved snapshot when the .db file is missing."""
    if DB_PATH.exists() or not SEED_PATH.exists():
        return
    con = sqlite3.connect(DB_PATH)
    try:
        con.executescript(SEED_PATH.read_text(encoding="utf-8"))
        con.commit()
    finally:
        con.close()
    print(f" * Restored saved data from {SEED_PATH.name}")


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def init_db():
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'user',
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS lands (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            land_code TEXT UNIQUE NOT NULL,
            title TEXT NOT NULL,
            owner_id INTEGER NOT NULL,
            location TEXT NOT NULL,
            area REAL NOT NULL,
            price REAL NOT NULL,
            latitude REAL NOT NULL,
            longitude REAL NOT NULL,
            document_name TEXT,
            document_path TEXT,
            document_hash TEXT,
            document_cid TEXT,
            fraud_score REAL,
            fraud_status TEXT DEFAULT 'Pending',
            created_at TEXT NOT NULL,
            FOREIGN KEY(owner_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tx_hash TEXT UNIQUE NOT NULL,
            land_id INTEGER NOT NULL,
            tx_type TEXT NOT NULL,
            from_owner TEXT,
            to_owner TEXT NOT NULL,
            payload_hash TEXT NOT NULL,
            previous_hash TEXT NOT NULL,
            block_hash TEXT NOT NULL,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY(land_id) REFERENCES lands(id)
        );
        CREATE TABLE IF NOT EXISTS transfer_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            land_id INTEGER NOT NULL,
            from_owner INTEGER NOT NULL,
            to_email TEXT NOT NULL,
            note TEXT,
            status TEXT NOT NULL DEFAULT 'Pending',
            created_at TEXT NOT NULL,
            FOREIGN KEY(land_id) REFERENCES lands(id)
        );
        """)
        # A local demonstration account makes the app immediately testable.
        admin = con.execute("SELECT id FROM users WHERE email=?", ("admin@landchain.local",)).fetchone()
        if not admin:
            con.execute(
                "INSERT INTO users(name,email,password_hash,role,created_at) VALUES(?,?,?,?,?)",
                ("Demo Administrator", "admin@landchain.local",
                 generate_password_hash("Admin123!"), "admin", now())
            )


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to continue.", "warning")
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper


def current_user():
    if "user_id" not in session:
        return None
    with db() as con:
        return con.execute("SELECT id,name,email,role FROM users WHERE id=?", (session["user_id"],)).fetchone()


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def fraud_check(location, area, price, latitude, longitude, owner_id, exclude_id=None):
    """Isolation Forest anomaly screening using the paper's feature families.
    This is a prototype model trained on available local records plus synthetic baseline rows.
    A flag is a review signal, not proof of fraud.
    """
    with db() as con:
        rows = con.execute("SELECT area,price,latitude,longitude,owner_id FROM lands").fetchall()
    samples = []
    for r in rows:
        samples.append([float(r["price"]), float(r["area"]), float(r["owner_id"]),
                        float(r["latitude"]), float(r["longitude"])])
    # Stable synthetic baseline so first-time use can still run anomaly screening.
    rng = np.random.default_rng(17) if np is not None else None
    if np is not None:
        baseline = np.column_stack([
            rng.normal(2500000, 900000, 80).clip(100000, 10000000),
            rng.normal(1200, 450, 80).clip(100, 10000),
            rng.integers(1, 30, 80),
            rng.normal(13.05, 0.35, 80),
            rng.normal(80.25, 0.35, 80)
        ]).tolist()
        samples.extend(baseline)
        candidate = [float(price), float(area), float(owner_id), float(latitude), float(longitude)]
        model = IsolationForest(contamination=0.08, random_state=42, n_estimators=120)
        model.fit(np.asarray(samples, dtype=float))
        decision = float(model.decision_function([candidate])[0])
        # Convert sklearn decision score to an intuitive 0-1 risk indicator.
        risk = max(0.0, min(1.0, 0.5 - decision * 1.8))
    else:
        risk = 0.0
    with db() as con:
        duplicate = con.execute(
            "SELECT id FROM lands WHERE lower(location)=lower(?) AND abs(area-?) < 0.001 AND id != ?",
            (location, area, exclude_id or -1)
        ).fetchone()
    if duplicate:
        risk = max(risk, 0.95)
    return round(risk, 3), bool(duplicate)


def create_ledger_transaction(land_id, tx_type, from_owner, to_owner, payload):
    """Local tamper-evident hash-chain ledger.
    Replace this adapter with Web3.py + a deployed contract for Sepolia/mainnet use.
    """
    timestamp = now()
    payload_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    with db() as con:
        last = con.execute("SELECT block_hash FROM transactions ORDER BY id DESC LIMIT 1").fetchone()
        previous = last["block_hash"] if last else "GENESIS"
        tx_hash = "0x" + hashlib.sha256(
            f"{land_id}|{tx_type}|{from_owner}|{to_owner}|{payload_hash}|{timestamp}|{secrets.token_hex(8)}".encode()
        ).hexdigest()
        block_hash = hashlib.sha256(f"{previous}|{tx_hash}|{timestamp}".encode()).hexdigest()
        con.execute("""INSERT INTO transactions
            (tx_hash,land_id,tx_type,from_owner,to_owner,payload_hash,previous_hash,block_hash,status,created_at)
            VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (tx_hash, land_id, tx_type, from_owner, to_owner, payload_hash, previous, block_hash, "Confirmed (local demo ledger)", timestamp))
    return tx_hash


def verify_ledger():
    with db() as con:
        rows = con.execute("SELECT * FROM transactions ORDER BY id").fetchall()
    previous = "GENESIS"
    for row in rows:
        expected = hashlib.sha256(f"{previous}|{row['tx_hash']}|{row['created_at']}".encode()).hexdigest()
        if row["previous_hash"] != previous or row["block_hash"] != expected:
            return False
        previous = row["block_hash"]
    return True


@app.context_processor
def inject_globals():
    return {"logged_user": current_user(), "ledger_valid": verify_ledger()}


@app.route("/")
def home():
    with db() as con:
        stats = {
            "lands": con.execute("SELECT COUNT(*) FROM lands").fetchone()[0],
            "transactions": con.execute("SELECT COUNT(*) FROM transactions").fetchone()[0],
            "flagged": con.execute("SELECT COUNT(*) FROM lands WHERE fraud_status='Review required'").fetchone()[0],
            "users": con.execute("SELECT COUNT(*) FROM users").fetchone()[0],
        }
        recent = con.execute("""SELECT t.*,l.land_code,l.title FROM transactions t
                                JOIN lands l ON l.id=t.land_id ORDER BY t.id DESC LIMIT 5""").fetchall()
    return render_template("home.html", stats=stats, recent=recent)


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not name or not email or len(password) < 8:
            flash("Enter your name, a valid email and a password of at least 8 characters.", "danger")
        else:
            try:
                with db() as con:
                    con.execute("INSERT INTO users(name,email,password_hash,created_at) VALUES(?,?,?,?)",
                                (name, email, generate_password_hash(password), now()))
                flash("Account created. Please log in.", "success")
                return redirect(url_for("login"))
            except sqlite3.IntegrityError:
                flash("An account with that email already exists.", "danger")
    return render_template("auth.html", mode="register")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        with db() as con:
            user = con.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            flash(f"Welcome, {user['name']}.", "success")
            return redirect(url_for("dashboard"))
        flash("Invalid email or password.", "danger")
    return render_template("auth.html", mode="login")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("home"))


@app.route("/dashboard")
@login_required
def dashboard():
    user = current_user()
    with db() as con:
        if user["role"] == "admin":
            lands = con.execute("""SELECT l.*,u.name owner_name FROM lands l JOIN users u ON u.id=l.owner_id
                                   ORDER BY l.id DESC""").fetchall()
        else:
            lands = con.execute("""SELECT l.*,u.name owner_name FROM lands l JOIN users u ON u.id=l.owner_id
                                   WHERE l.owner_id=? ORDER BY l.id DESC""", (user["id"],)).fetchall()
        txs = con.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
    return render_template("dashboard.html", lands=lands, txs=txs)


@app.route("/lands/new", methods=["GET", "POST"])
@login_required
def land_new():
    if request.method == "POST":
        try:
            title = request.form["title"].strip()
            location = request.form["location"].strip()
            area = float(request.form["area"])
            price = float(request.form["price"])
            lat = float(request.form["latitude"])
            lon = float(request.form["longitude"])
            if not title or not location or area <= 0 or price < 0 or not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise ValueError()
        except (KeyError, ValueError):
            flash("Please enter valid land details and geographic coordinates.", "danger")
            return render_template("land_form.html")
        code = "LAND-" + uuid.uuid4().hex[:10].upper()
        file = request.files.get("document")
        filename = stored_path = doc_hash = cid = None
        if file and file.filename:
            if not allowed_file(file.filename):
                flash("Allowed document formats: PDF, PNG, JPG and JPEG.", "danger")
                return render_template("land_form.html")
            filename = secure_filename(file.filename)
            stored_name = uuid.uuid4().hex + "_" + filename
            path = UPLOAD_DIR / stored_name
            file.save(path)
            doc_hash = hashlib.sha256(path.read_bytes()).hexdigest()
            stored_path = stored_name
            # Local demo CID: deterministic content identifier-like value, not an IPFS CID.
            cid = "local-" + doc_hash[:40]
        risk, duplicate = fraud_check(location, area, price, lat, lon, session["user_id"])
        fraud_status = "Review required" if duplicate or risk >= 0.65 else "No anomaly detected"
        with db() as con:
            cur = con.execute("""INSERT INTO lands
                (land_code,title,owner_id,location,area,price,latitude,longitude,document_name,document_path,
                 document_hash,document_cid,fraud_score,fraud_status,created_at)
                 VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (code,title,session["user_id"],location,area,price,lat,lon,filename,stored_path,doc_hash,cid,risk,fraud_status,now()))
            land_id = cur.lastrowid
        tx = create_ledger_transaction(land_id, "LAND_REGISTRATION", None, current_user()["email"],
                                       {"land_code":code,"title":title,"document_hash":doc_hash,"document_cid":cid})
        qr = qrcode.make(url_for("land_detail", land_id=land_id, _external=True))
        qr.save(QR_DIR / f"land-{land_id}.png")
        flash(f"Land registered. Transaction: {tx[:18]}…", "success")
        return redirect(url_for("land_detail", land_id=land_id))
    return render_template("land_form.html")


@app.route("/lands/<int:land_id>")
@login_required
def land_detail(land_id):
    with db() as con:
        land = con.execute("""SELECT l.*,u.name owner_name,u.email owner_email FROM lands l
                              JOIN users u ON u.id=l.owner_id WHERE l.id=?""", (land_id,)).fetchone()
        txs = con.execute("SELECT * FROM transactions WHERE land_id=? ORDER BY id DESC", (land_id,)).fetchall()
        transfers = con.execute("""SELECT r.*,u.name from_name FROM transfer_requests r JOIN users u ON u.id=r.from_owner
                                   WHERE r.land_id=? ORDER BY r.id DESC""", (land_id,)).fetchall()
    if not land:
        abort(404)
    if current_user()["role"] != "admin" and land["owner_id"] != session["user_id"]:
        abort(403)
    return render_template("land_detail.html", land=land, txs=txs, transfers=transfers)


@app.route("/documents")
@login_required
def documents():
    with db() as con:
        if current_user()["role"] == "admin":
            rows = con.execute("SELECT * FROM lands WHERE document_path IS NOT NULL ORDER BY id DESC").fetchall()
        else:
            rows = con.execute("SELECT * FROM lands WHERE owner_id=? AND document_path IS NOT NULL ORDER BY id DESC",
                               (session["user_id"],)).fetchall()
    return render_template("documents.html", lands=rows)


@app.route("/uploads/<path:filename>")
@login_required
def uploaded_file(filename):
    # Only owner or admin can retrieve the document.
    with db() as con:
        row = con.execute("SELECT owner_id FROM lands WHERE document_path=?", (filename,)).fetchone()
    if not row or (row["owner_id"] != session["user_id"] and current_user()["role"] != "admin"):
        abort(403)
    return send_from_directory(UPLOAD_DIR, filename, as_attachment=True)


@app.route("/transactions")
@login_required
def transactions():
    with db() as con:
        if current_user()["role"] == "admin":
            rows = con.execute("""SELECT t.*,l.land_code,l.title FROM transactions t JOIN lands l ON l.id=t.land_id
                                  ORDER BY t.id DESC""").fetchall()
        else:
            rows = con.execute("""SELECT t.*,l.land_code,l.title FROM transactions t JOIN lands l ON l.id=t.land_id
                                  WHERE l.owner_id=? ORDER BY t.id DESC""", (session["user_id"],)).fetchall()
    return render_template("transactions.html", transactions=rows, valid=verify_ledger())


@app.route("/fraud")
@login_required
def fraud():
    with db() as con:
        if current_user()["role"] == "admin":
            rows = con.execute("""SELECT l.*,u.name owner_name FROM lands l JOIN users u ON u.id=l.owner_id
                                  ORDER BY l.fraud_score DESC""").fetchall()
        else:
            rows = con.execute("SELECT * FROM lands WHERE owner_id=? ORDER BY fraud_score DESC",
                               (session["user_id"],)).fetchall()
    return render_template("fraud.html", lands=rows)


@app.route("/map")
@login_required
def land_map():
    with db() as con:
        if current_user()["role"] == "admin":
            rows = con.execute("SELECT id,land_code,title,location,latitude,longitude,fraud_status FROM lands").fetchall()
        else:
            rows = con.execute("""SELECT id,land_code,title,location,latitude,longitude,fraud_status FROM lands
                                  WHERE owner_id=?""", (session["user_id"],)).fetchall()
    return render_template("map.html", lands=[dict(r) for r in rows])


@app.route("/transfers", methods=["GET", "POST"])
@login_required
def transfers():
    user = current_user()
    if request.method == "POST":
        try:
            land_id = int(request.form["land_id"])
            email = request.form["to_email"].strip().lower()
            note = request.form.get("note", "").strip()
        except (ValueError, KeyError):
            flash("Please choose a land record and enter the recipient email.", "danger")
            return redirect(url_for("transfers"))
        with db() as con:
            land = con.execute("SELECT * FROM lands WHERE id=?", (land_id,)).fetchone()
            recipient = con.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()
            if not land or (land["owner_id"] != user["id"] and user["role"] != "admin"):
                flash("You can only request transfer of a land record you own.", "danger")
            elif not recipient:
                flash("Recipient must create an account before receiving a transfer.", "danger")
            elif recipient["id"] == land["owner_id"]:
                flash("The recipient is already the owner.", "warning")
            else:
                con.execute("INSERT INTO transfer_requests(land_id,from_owner,to_email,note,created_at) VALUES(?,?,?,?,?)",
                            (land_id,land["owner_id"],email,note,now()))
                flash("Ownership transfer request submitted for administrator review.", "success")
        return redirect(url_for("transfers"))
    with db() as con:
        if user["role"] == "admin":
            owned = con.execute("SELECT * FROM lands ORDER BY id DESC").fetchall()
            requests = con.execute("""SELECT r.*,l.land_code,l.title,u.name from_name FROM transfer_requests r
                                      JOIN lands l ON l.id=r.land_id JOIN users u ON u.id=r.from_owner
                                      ORDER BY r.id DESC""").fetchall()
        else:
            owned = con.execute("SELECT * FROM lands WHERE owner_id=? ORDER BY id DESC", (user["id"],)).fetchall()
            requests = con.execute("""SELECT r.*,l.land_code,l.title FROM transfer_requests r
                                      JOIN lands l ON l.id=r.land_id WHERE r.from_owner=? ORDER BY r.id DESC""",
                                   (user["id"],)).fetchall()
    return render_template("transfers.html", lands=owned, requests=requests)


@app.route("/transfers/<int:req_id>/approve", methods=["POST"])
@login_required
def approve_transfer(req_id):
    if current_user()["role"] != "admin":
        abort(403)
    with db() as con:
        req = con.execute("SELECT * FROM transfer_requests WHERE id=? AND status='Pending'", (req_id,)).fetchone()
        recipient = con.execute("SELECT * FROM users WHERE email=?", (req["to_email"],)).fetchone() if req else None
        land = con.execute("SELECT * FROM lands WHERE id=?", (req["land_id"],)).fetchone() if req else None
        if not req or not recipient or not land or land["owner_id"] != req["from_owner"]:
            flash("Transfer request could not be approved; its state may have changed.", "danger")
            return redirect(url_for("transfers"))
        old_email = con.execute("SELECT email FROM users WHERE id=?", (land["owner_id"],)).fetchone()["email"]
        con.execute("UPDATE lands SET owner_id=? WHERE id=?", (recipient["id"], land["id"]))
        con.execute("UPDATE transfer_requests SET status='Approved' WHERE id=?", (req_id,))
    tx = create_ledger_transaction(land["id"], "OWNERSHIP_TRANSFER", old_email, recipient["email"],
                                   {"land_code":land["land_code"],"from":old_email,"to":recipient["email"]})
    flash(f"Transfer approved and added to the local ledger ({tx[:18]}…).", "success")
    return redirect(url_for("transfers"))


@app.route("/verify/<int:land_id>")
@login_required
def verify_land(land_id):
    with db() as con:
        land = con.execute("SELECT * FROM lands WHERE id=?", (land_id,)).fetchone()
    if not land:
        abort(404)
    return render_template("verify.html", land=land, valid=verify_ledger())


@app.errorhandler(413)
def too_large(_):
    flash("File too large. Maximum upload size is 16 MB.", "danger")
    return redirect(url_for("land_new"))


@app.after_request
def snapshot_after_changes(response):
    # Any form submission (register, add land, transfer, approve...) may change data.
    if request.method == "POST":
        try:
            save_snapshot()
        except Exception as exc:  # never break the request because of a backup
            app.logger.warning("Snapshot failed: %s", exc)
    return response


def regenerate_missing_qr_codes():
    """Recreate QR images for saved lands whose PNG file is missing."""
    base_url = os.environ.get("APP_BASE_URL", "http://127.0.0.1:5001")
    with db() as con:
        ids = [r["id"] for r in con.execute("SELECT id FROM lands").fetchall()]
    with app.test_request_context(base_url=base_url):
        for land_id in ids:
            path = QR_DIR / f"land-{land_id}.png"
            if not path.exists():
                qrcode.make(url_for("land_detail", land_id=land_id, _external=True)).save(path)


restore_snapshot_if_needed()
init_db()
save_snapshot()
regenerate_missing_qr_codes()

if __name__ == "__main__":
    # Port 5000 is used by AirPlay Receiver on macOS, so default to 5001.
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5001)), debug=True)
