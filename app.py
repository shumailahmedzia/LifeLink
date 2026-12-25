import csv
import io
import os
import secrets
from datetime import date, datetime
from functools import wraps

from flask import (Flask, Response, abort, flash, jsonify, redirect,
                   render_template, request, session, url_for)
from werkzeug.exceptions import HTTPException
# LOGIN DISABLED: needed again when login and register are restored
# from werkzeug.security import check_password_hash, generate_password_hash

from lifelink.constants import (BLOOD_GROUPS, CITIES, COMPATIBLE, DONATION_GAP_DAYS,
                                URGENCY)
from lifelink.db import Database
from lifelink.insights import Insights, load_sample_activity, ready
from lifelink.manager import RequestManager
from lifelink.patterns.state import InvalidAction
from lifelink.patterns.strategy import STRATEGIES
from seed import seed

# TEST MODE: pick one of these accounts in the header instead of logging in.
# Anyone who can open the app can use them, so restore login before sharing it.
TEST_ACCOUNTS = {
    "hospital": ("Hospital", "hospital@demo.test"),
    "donor": ("Donor", "donor@demo.test"),
    "admin": ("Admin", "admin@demo.test"),
    "clinic": ("Unverified hospital", "clinic@demo.test"),
}


def create_app(db_path="lifelink.db"):
    app = Flask(__name__)
    app.secret_key = os.environ.get("LIFELINK_SECRET") or secrets.token_hex(16)
    db = Database(db_path)
    seed(db)
    manager = RequestManager(db)
    insights = Insights(db, manager)

    def current_user():
        return manager.user(session["uid"]) if "uid" in session else None

    @app.before_request
    def csrf_protect():
        # Only real pages may start a session. A favicon or static request running
        # alongside a page would otherwise overwrite that page's session cookie.
        if request.endpoint not in (None, "static"):
            session.setdefault("csrf", secrets.token_hex(16))
        if request.method == "POST" and (
                "csrf" not in session or request.form.get("csrf") != session["csrf"]):
            abort(400, "Form expired, please go back and reload")

    @app.context_processor
    def common():
        return dict(me=current_user(), groups=BLOOD_GROUPS, cities=list(CITIES),
                    csrf=session.get("csrf"), test_accounts=TEST_ACCOUNTS)

    @app.template_filter("when")
    def when(value):
        try:
            return datetime.fromisoformat(value).strftime("%d %b %Y, %H:%M")
        except (TypeError, ValueError):
            return value or ""

    @app.errorhandler(HTTPException)
    def show_error(error):
        return render_template("error.html", error=error), error.code

    def login_required(*roles):
        def decorator(view):
            @wraps(view)
            def wrapped(*args, **kwargs):
                user = current_user()
                if not user:
                    return redirect(url_for("welcome"))
                if roles and user.role not in roles:
                    abort(403)
                return view(user, *args, **kwargs)
            return wrapped
        return decorator

    @app.route("/")
    def welcome():
        return render_template("welcome.html")

    @app.route("/as/<account>")
    def use_account(account):
        """TEST MODE: replaces login. Delete this route when login is restored."""
        if account not in TEST_ACCOUNTS:
            abort(404)
        row = db.one("SELECT id FROM users WHERE email=?", (TEST_ACCOUNTS[account][1],))
        if not row:
            abort(404)
        session.clear()
        session["uid"] = row["id"]
        session["csrf"] = secrets.token_hex(16)
        return redirect(url_for("dashboard"))

    @app.route("/story")
    def home():
        donors = manager.donors()
        dots = {}
        for d in donors:
            if d.available:
                dots[d.city] = dots.get(d.city, 0) + 1
        stats = dict(
            donors=len(donors),
            saved=db.one("SELECT COUNT(*) c FROM requests WHERE state='Fulfilled'")["c"],
            open=db.one("SELECT COUNT(*) c FROM requests WHERE state='Open'")["c"])
        latest = db.one("SELECT state FROM requests ORDER BY id DESC LIMIT 1")
        return render_template("index.html", stats=stats, dots=dots,
                               coords=CITIES, compatible=COMPATIBLE,
                               latest=latest["state"] if latest else "None yet")

    # LOGIN DISABLED: uncomment this block (and the import above) to restore it.
    # @app.route("/register", methods=["GET", "POST"])
    # def register():
    #     if request.method == "POST":
    #         f = request.form
    #         role, email = f.get("role"), f.get("email", "").strip().lower()
    #         name, password = f.get("name", "").strip(), f.get("password", "")
    #         group = f.get("blood_group")
    #         if (role not in ("donor", "hospital") or not name or "@" not in email
    #                 or len(password) < 6 or f.get("city") not in CITIES
    #                 or (role == "donor" and group not in BLOOD_GROUPS)):
    #             flash("Fill every field. Password needs at least 6 characters.")
    #         elif db.one("SELECT 1 FROM users WHERE email=?", (email,)):
    #             flash("That email is already registered.")
    #         else:
    #             session["uid"] = db.execute(
    #                 "INSERT INTO users(role,name,email,password,city,phone,blood_group)"
    #                 " VALUES(?,?,?,?,?,?,?)",
    #                 (role, name, email, generate_password_hash(password), f["city"],
    #                  f.get("phone", ""), group if role == "donor" else None))
    #             return redirect(url_for("dashboard"))
    #     return render_template("register.html", role=request.args.get("role", "donor"))
    #
    # @app.route("/login", methods=["GET", "POST"])
    # def login():
    #     if request.method == "POST":
    #         row = db.one("SELECT * FROM users WHERE email=?",
    #                      (request.form.get("email", "").strip().lower(),))
    #         if row and check_password_hash(row["password"],
    #                                        request.form.get("password", "")):
    #             session.clear()
    #             session["uid"] = row["id"]
    #             return redirect(url_for("dashboard"))
    #         flash("Wrong email or password.")
    #     return render_template("login.html")
    #
    # @app.post("/logout")
    # def logout():
    #     session.clear()
    #     return redirect(url_for("welcome"))

    BASE = ("SELECT r.*, h.name hospital, h.phone hospital_phone, d.name donor, "
            "d.phone donor_phone, "
            "(SELECT COUNT(*) FROM matches a WHERE a.request_id=r.id) alerted "
            "FROM requests r JOIN users h ON h.id=r.hospital_id "
            "LEFT JOIN users d ON d.id=r.donor_id ")

    def requests_for(user):
        if user.role == "donor":
            return db.query(
                BASE + "JOIN matches m ON m.request_id=r.id WHERE m.donor_id=? "
                "AND (r.state='Open' OR r.donor_id=?) ORDER BY r.id DESC",
                (user.id, user.id))
        if user.role == "hospital":
            return db.query(BASE + "WHERE r.hospital_id=? ORDER BY r.id DESC", (user.id,))
        return db.query(BASE + "ORDER BY r.id DESC")

    def inbox_for(user):
        return db.query("SELECT * FROM inbox WHERE user_id=? ORDER BY id DESC LIMIT 6",
                        (user.id,))

    def days_to_wait(donor):
        if not donor.last_donation:
            return 0
        return max(0, DONATION_GAP_DAYS - (date.today() - donor.last_donation).days)

    @app.route("/dashboard")
    @login_required()
    def dashboard(user):
        data = dict(requests=requests_for(user), inbox=inbox_for(user), tab="home",
                    supply=insights.supply())
        if user.role == "donor":
            wait = days_to_wait(user)
            data.update(wait=wait,
                        ready=round(100 * (DONATION_GAP_DAYS - wait) / DONATION_GAP_DAYS),
                        next_badge=next(((name, need) for name, need in
                                         (("Bronze", 1), ("Silver", 5), ("Gold", 10))
                                         if user.donations < need), None),
                        rank=next(d["rank"] for d in insights.leaderboard()
                                  if d["id"] == user.id))
        elif user.role == "hospital":
            data["trend"] = insights.trend(hospital_id=user.id)
        elif user.role == "admin":
            data["hospitals"] = db.query("SELECT * FROM users WHERE role='hospital'")
            data.update(trend=insights.trend(), totals=insights.totals(),
                        cities_data=insights.cities())
        return render_template(user.dashboard, **data)

    @app.route("/find")
    @login_required()
    def find(user):
        # no phone numbers here: they are shared only after a match
        donors = [dict(name=d.name, group=d.blood_group, city=d.city,
                       donations=d.donations)
                  for d in manager.donors() if ready(d)]
        return render_template("find.html", donors=donors, compatible=COMPATIBLE,
                               tab="find")

    @app.route("/request/<int:rid>")
    @login_required()
    def track(user, rid):
        row = next((r for r in requests_for(user) if r["id"] == rid), None)
        if not row:
            abort(404)
        candidates = insights.candidates(row) if user.role != "donor" else []
        return render_template("track.html", r=row, candidates=candidates,
                               tab="activity")

    @app.route("/activity")
    @login_required()
    def activity(user):
        return render_template("activity.html", requests=requests_for(user),
                               inbox=inbox_for(user), tab="activity")

    @app.route("/profile")
    @login_required()
    def profile(user):
        history = []
        if user.role == "donor":
            history = db.query(BASE + "WHERE r.donor_id=? AND r.state='Fulfilled' "
                               "ORDER BY r.id DESC", (user.id,))
        return render_template("profile.html", history=history, tab="me")

    @app.route("/heroes")
    @login_required()
    def heroes(user):
        return render_template("heroes.html", board=insights.leaderboard(),
                               totals=insights.totals(), tab="heroes")

    @app.route("/guide")
    def guide():
        return render_template("guide.html", compatible=COMPATIBLE,
                               gap=DONATION_GAP_DAYS, tab="guide")

    @app.route("/certificate")
    @login_required("donor")
    def certificate(user):
        return render_template("certificate.html", today=date.today(), tab="me")

    @app.route("/export.csv")
    @login_required()
    def export(user):
        def safe(value):  # stops a spreadsheet running a name as a formula
            text = "" if value is None else str(value)
            return "'" + text if text[:1] in ("=", "+", "-", "@") else text
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(["Request", "Blood group", "Units", "Urgency", "Hospital",
                         "City", "Status", "Donor", "Posted"])
        for r in requests_for(user):
            writer.writerow([safe(r[k]) for k in (
                "id", "blood_group", "units", "urgency", "hospital", "city",
                "state", "donor", "created")])
        return Response(out.getvalue(), mimetype="text/csv", headers={
            "Content-Disposition": "attachment; filename=lifelink-requests.csv"})

    @app.route("/api/live")
    @login_required()
    def live(user):
        """Polled by the header for the alert bell and quick search."""
        return jsonify(
            user=user.id,
            inbox=[dict(id=m["id"], channel=m["channel"], message=m["message"],
                        when=when(m["created"])) for m in inbox_for(user)],
            requests=[dict(id=r["id"], group=r["blood_group"], city=r["city"],
                           state=r["state"], hospital=r["hospital"])
                      for r in requests_for(user)[:50]])

    @app.route("/api/preview")
    @login_required("hospital")
    def preview(user):
        a = request.args
        if (a.get("group") not in BLOOD_GROUPS or a.get("city") not in CITIES
                or a.get("urgency") not in URGENCY or a.get("strategy") not in STRATEGIES):
            abort(400)
        return jsonify(insights.preview(user, a["group"], a["city"], a["urgency"],
                                        a["strategy"]))

    @app.post("/demo")
    @login_required("admin")
    def demo(user):
        """TEST MODE: fills the charts with fictional requests."""
        load_sample_activity(db, manager)
        flash("Sample activity added.")
        return redirect(url_for("dashboard"))

    @app.route("/new")
    @login_required("hospital")
    def request_form(user):
        picked, city = request.args.get("group"), request.args.get("city")
        return render_template("new_request.html", urgency=URGENCY,
                               strategies=STRATEGIES, tab="new",
                               picked=picked if picked in BLOOD_GROUPS else "A+",
                               picked_city=city if city in CITIES else user.city)

    def run(action, rid, done):
        try:
            action()
        except InvalidAction as error:
            flash(str(error))
            return redirect(url_for("dashboard"))
        flash(done)
        return redirect(url_for("track", rid=rid))

    @app.post("/requests")
    @login_required("hospital")
    def new_request(user):
        f = request.form
        units = f.get("units", "")
        try:
            made, matched = manager.create(
                user, f.get("blood_group"), f.get("city"), f.get("urgency"),
                int(units) if units.isdecimal() else 0, f.get("strategy"))
        except InvalidAction as error:
            flash(str(error))
            return redirect(url_for("request_form"))
        count = len(matched)
        flash(f"Request posted. {count} donor{'' if count == 1 else 's'} notified.")
        return redirect(url_for("track", rid=made.id))

    @app.post("/requests/<int:rid>/<action>")
    @login_required()
    def request_action(user, rid, action):
        if action == "accept" and user.role == "donor":
            return run(lambda: manager.accept(rid, user), rid,
                       "Request accepted. The hospital has been notified.")
        if action == "fulfil" and user.role in ("hospital", "admin"):
            return run(lambda: manager.fulfil(rid, user), rid,
                       "Request marked as fulfilled.")
        if action == "cancel" and user.role in ("hospital", "admin"):
            return run(lambda: manager.cancel(rid, user), rid,
                       "Request cancelled.")
        abort(403)

    @app.post("/availability")
    @login_required("donor")
    def availability(user):
        db.execute("UPDATE users SET available=? WHERE id=?",
                   (int(not user.available), user.id))
        flash("You are marked as unavailable." if user.available
              else "You are marked as available.")
        return redirect(url_for(
            "dashboard" if request.form.get("back") == "home" else "profile"))

    @app.post("/verify/<int:hid>")
    @login_required("admin")
    def verify(user, hid):
        db.execute("UPDATE users SET verified=1 WHERE id=? AND role='hospital'", (hid,))
        return redirect(url_for("dashboard"))

    return app


if __name__ == "__main__":
    create_app().run(port=5000)
