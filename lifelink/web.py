"""CONTROLLER LAYER: LifeLink's web pages. Each route below answers one address (URL).

A route does three small things:
  1. reads what the visitor sent,
  2. runs a command (actions) or asks the insights (figures),
  3. shows a template or redirects to another page.

app.py in the main folder starts the site.

WHAT IS WHERE, from top to bottom
    Things every page needs    file versions, emails, Urdu, CSRF check, login_required
    Public pages               /  /start
    Sign up, log in, log out   /register  /login  /forgot  /reset  /switch  /logout
    Helpers for the database   requests_for() decides which requests a user may see
    Dashboard                  /dashboard, with other figures for each role
    Pages                      /find  /map  /request/5  /activity  /profile  /reports  ...
    Data for the JavaScript    /api/live  /api/preview
    Making a request           /new  /requests  /ask
    Changing a request         /requests/5/accept  (also confirm, fulfil, cancel, undo ...)
    Settings                   /availability  /location  /profile  /password  /verify

WHAT HAPPENS ON EVERY VISIT
    before_request functions -> login_required -> the route -> after_request functions
"""
import base64
import csv
import hashlib
import hmac
import io
import os
import re
import secrets
import time
from datetime import date, datetime, timedelta
from functools import wraps
from pathlib import Path

from flask import (Flask, Response, abort, flash, jsonify, redirect,
                   render_template, request, session, url_for)
from itsdangerous import BadSignature, URLSafeTimedSerializer
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash

from lifelink.constants import (BLOOD_GROUPS, CITIES, COMPATIBLE, DONATION_GAP_DAYS,
                                STATE_LABELS, URGENCY)
from lifelink.insights import Insights, ready
from lifelink.limits import MINUTES, TryLimit
from lifelink.manager import RequestManager, free_slots
from lifelink.patterns.chain import km_between
from lifelink.patterns.command import (UNDO_MINUTES, AcceptRequest, AskForBlood,
                                       CancelRequest, CommandHistory, ConfirmRequest,
                                       CreateRequest, DropDonor, FulfilRequest,
                                       PickTime)
from lifelink.patterns.state import InvalidAction
from lifelink.patterns.strategy import STRATEGIES
from lifelink.urdu import translate_page
from lifelink.urdu_words import PATTERNS, WORDS

FOLDER = Path(__file__).resolve().parent.parent  # where templates/ and static/ are


RESET_SECONDS = 60 * 60  # a link for a new password works for an hour
PIN_LIMIT_KM = 60  # a hospital's exact location must be this close to its city


def number(text):
    """Turns form text into a whole number. Anything else becomes 0."""
    return int(text) if text.isdecimal() else 0


def create_app(db):
    """Builds the website on a database. Tests give it their own empty one."""
    app = Flask(__name__, root_path=str(FOLDER))
    # The secret key signs the session cookie, so nobody can fake being logged in
    app.secret_key = os.environ.get("LIFELINK_SECRET") or secrets.token_hex(16)
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    if os.environ.get("VERCEL"):
        # Vercel runs several copies of the site, and all of them need the same key
        if not os.environ.get("LIFELINK_SECRET"):
            raise RuntimeError("Set LIFELINK_SECRET in Vercel")
        app.config["SESSION_COOKIE_SECURE"] = True  # only over https
        os.environ["TZ"] = "PKT-5"  # Pakistan time, 5 hours ahead of UTC
        if hasattr(time, "tzset"):  # Windows does not have it
            time.tzset()
    # The objects that do the work. The routes below only pass things on to them.
    manager = RequestManager(db)           # the rules
    history = CommandHistory(db, manager)  # runs, logs and undoes every action
    insights = Insights(db, manager)
    limit = TryLimit(db)  # against guessing passwords
    reset_links = URLSafeTimedSerializer(app.secret_key, salt="new-password")
    app.manager = manager  # lets the tests reach it

    # ---------- Things every page needs ----------

    def site_url():
        """The address of this site, for links in emails and shared messages.
        The address in the visitor's request can be forged, so online it is not used."""
        own = os.environ.get("LIFELINK_URL")
        vercel = os.environ.get("VERCEL_PROJECT_PRODUCTION_URL")
        return (own or (f"https://{vercel}" if vercel else request.host_url)).rstrip("/")

    # Browsers may keep every file in static/ for a year. When a file changes, its version
    # changes, so its address is a new one and the browser loads it again.
    versions = {}  # {file name: (time of the last change, version)}

    def version_of(filename):
        """A short code made from the contents of a file, or None if there is no such file."""
        path = FOLDER / "static" / filename
        if not path.is_file():
            return None
        changed = path.stat().st_mtime_ns
        if versions.get(filename, (None,))[0] != changed:
            versions[filename] = (changed, hashlib.sha256(path.read_bytes()).hexdigest()[:10])
        return versions[filename][1]

    @app.url_defaults
    def add_version(endpoint, values):
        """Lets url_for("static", ...) add the version by itself."""
        if endpoint == "static":
            values.setdefault("v", version_of(values["filename"]))

    @app.after_request
    def keep_files(response):
        """Tells the browser that it may keep a file from static/."""
        if request.endpoint == "static" and response.status_code in (200, 304):
            name = request.view_args["filename"]
            # The style sheets name the fonts without a version, but those never change
            if name.startswith("fonts/") or request.args.get("v") == version_of(name):
                response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
                response.headers["Vercel-CDN-Cache-Control"] = "max-age=31536000"
        return response

    @app.before_request
    def empty_outbox():
        """Emails of an earlier page that failed must not go out with this one."""
        manager.outbox.clear()

    @app.after_request
    def send_emails(response):
        """The page is ready, so now send the emails that it caused."""
        manager.outbox.send_all(site_url())
        return response

    def in_urdu():
        """True when this visitor chose Urdu."""
        return request.cookies.get("language") == "ur"

    @app.after_request
    def speak_urdu(response):
        """Every page is made in English, and translated here for visitors who chose Urdu."""
        if in_urdu() and response.mimetype == "text/html":
            response.set_data(translate_page(response.get_data(as_text=True)))
        return response

    @app.post("/language")
    def language():
        """Remembers the choice of language for a year."""
        back = request.form.get("back", "/")
        # Only pages of this site, so nobody can use this to send people somewhere else
        if not re.fullmatch(r"/[\w/-]*", back) or back.startswith("//"):
            back = "/"
        response = redirect(back)
        response.set_cookie("language", "ur" if request.form.get("to") == "ur" else "en",
                            max_age=365 * 24 * 3600, samesite="Lax", httponly=True,
                            secure=app.config["SESSION_COOKIE_SECURE"])
        return response

    def current_user():
        """The user of this browser session, or None."""
        if "uid" not in session:
            return None
        return manager.user(session["uid"])

    def accounts_of(user):
        """The accounts of this person, as {role: id}. Usually one, but the owner has
        an admin, a hospital and a donor account with the same email and password."""
        rows = db.query("SELECT b.id, b.role FROM users a JOIN users b ON b.email=a.email "
                        "AND b.password=a.password WHERE a.id=? ORDER BY b.id", (user.id,))
        return {row["role"]: row["id"] for row in rows}

    @app.before_request
    def csrf_protect():
        """Every form carries a secret token. This stops other websites from
        sending forms in the visitor's name (a CSRF attack)."""
        # Only real pages may start a session. A favicon or static request running
        # alongside a page would otherwise overwrite that page's session cookie.
        if request.endpoint not in (None, "static"):
            session.setdefault("csrf", secrets.token_hex(16))
        if request.method == "POST":
            token_is_right = ("csrf" in session
                              and request.form.get("csrf") == session["csrf"])
            if not token_is_right:
                abort(400, "Form expired, please go back and reload")

    @app.context_processor
    def common():
        """Values that every template can use."""
        me = current_user()
        return dict(in_urdu=in_urdu(), urdu=dict(words=WORDS, patterns=PATTERNS),
                    me=me, groups=BLOOD_GROUPS, cities=list(CITIES),
                    csrf=session.get("csrf"), my_roles=accounts_of(me) if me else {})

    @app.template_filter("when")
    def when(value):
        """In a template, {{ date|when }} shows a date like 31 Jan 2026, 14:05."""
        try:
            return datetime.fromisoformat(value).strftime("%d %b %Y, %H:%M")
        except (TypeError, ValueError):
            return value or ""

    @app.template_filter("status")
    def status(state):
        """In a template, {{ state|status }} shows the friendly name of a state."""
        return STATE_LABELS.get(state, state)

    app.jinja_env.filters["zip"] = zip  # lets templates join two lists

    @app.errorhandler(HTTPException)
    def show_error(error):
        """Every abort(403), abort(404) and so on ends up here."""
        return render_template("error.html", error=error), error.code

    def login_required(*roles):
        """Protects a page. @login_required("donor") lets in donors only, and
        @login_required() lets in every user. The page receives the user."""
        def decorator(view):
            @wraps(view)
            def wrapped(*args, **kwargs):
                user = current_user()
                if not user:  # nobody chosen yet
                    return redirect(url_for("welcome"))
                if roles and user.role not in roles:
                    abort(403)  # logged in, but not allowed here
                return view(user, *args, **kwargs)
            return wrapped
        return decorator

    # ---------- Public pages ----------

    @app.route("/start")
    def welcome():
        """Log in or sign up."""
        return render_template("welcome.html", totals=insights.totals())

    @app.route("/story")
    def old_story():
        """The story used to be here. Old links still work."""
        return redirect(url_for("home"))

    @app.route("/")
    def home():
        """The landing page: the journey of a blood donation. It carries its styles and a
        small picture of the drop inside itself, so the first screen shows at once."""
        static = FOLDER / "static"
        css = "".join((static / "css" / name).read_text("utf-8")
                      for name in ("fonts.css", "story.css"))
        css = re.sub(r"/\*.*?\*/|\n\s*", "", css, flags=re.S).replace("../", "/static/")
        drop = base64.b64encode((static / "img/journey/drop-first.webp").read_bytes()).decode()
        return render_template("index.html", story_css=css, first_drop=drop)

    # ---------- Sign up, log in and log out ----------

    @app.route("/register", methods=["GET", "POST"])
    def register():
        """Creates a donor or hospital account. Admins cannot sign up here."""
        if request.method == "POST":
            form = request.form
            role = form.get("role")
            name = form.get("name", "").strip()
            email = form.get("email", "").strip().lower()
            password = form.get("password", "")
            city = form.get("city")
            group = form.get("blood_group") if role == "donor" else None
            valid = (role in ("donor", "hospital")
                     and name
                     and "@" in email
                     and len(password) >= 6
                     and city in CITIES
                     and (role == "hospital" or group in BLOOD_GROUPS))
            if not valid:
                flash("Fill every field. Password needs at least 6 characters.")
            elif db.one("SELECT 1 FROM users WHERE email=?", (email,)):
                flash("That email is already registered.")
            else:
                # Only a hash of the password is stored, never the password itself
                user_id = db.execute(
                    "INSERT INTO users(role,name,email,password,city,phone,blood_group)"
                    " VALUES(?,?,?,?,?,?,?)",
                    (role, name, email, generate_password_hash(password), city,
                     form.get("phone", ""), group))
                session.clear()
                session["uid"] = user_id  # logged in straight away
                return redirect(url_for("dashboard"))
        return render_template("register.html", role=request.args.get("role", "donor"))

    @app.route("/login", methods=["GET", "POST"])
    def login():
        """Shows the form (GET), or checks the email and password (POST)."""
        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            # Vercel puts the visitor's address in this header. Nobody else can set it there.
            visitor = (request.headers.get("X-Real-IP") if os.environ.get("VERCEL")
                       else request.remote_addr)
            here, anywhere = f"login:{email}:{visitor}", f"login:{email}"
            # Few tries from one place. More in total, so that a stranger who keeps
            # guessing does not lock the owner out straight away.
            if limit.blocked({here: 5, anywhere: 30}):
                flash(f"Too many wrong tries. Wait {MINUTES} minutes, or choose a new password.")
                return render_template("login.html"), 429
            # One email can have an account for each role. The first one opens.
            for row in db.query("SELECT * FROM users WHERE email=? ORDER BY id", (email,)):
                if check_password_hash(row["password"], password):
                    limit.clear(here)
                    session.clear()  # start a fresh session for this user
                    session["uid"] = row["id"]
                    return redirect(url_for("dashboard"))
            limit.add(here, anywhere)
            # Do not say which one was wrong, so nobody can test which emails exist
            flash("Wrong email or password.")
        return render_template("login.html")

    def fingerprint(row):
        """Changes with the password, so a link for a new password works only once."""
        return hashlib.sha256(row["password"].encode()).hexdigest()[:16]

    @app.route("/forgot", methods=["GET", "POST"])
    def forgot():
        """Emails a link to choose a new password."""
        # On your own computer the link is shown in the terminal instead
        local = not os.environ.get("VERCEL")
        if request.method == "POST" and (manager.outbox.ready or local):
            email = request.form.get("email", "").strip().lower()
            row = db.one("SELECT email, password FROM users WHERE email=? ORDER BY id", (email,))
            name = f"forgot:{email}"
            if row and not limit.blocked({name: 3}):
                limit.add(name)
                link = "/reset/" + reset_links.dumps([email, fingerprint(row)])
                manager.outbox.add(email, "Choose a new LifeLink password",
                                   "Open this link within an hour to choose a new password. "
                                   "If you did not ask for it, ignore this email.", link)
                if local and not manager.outbox.ready:
                    print("Link for a new password:", site_url() + link, flush=True)
            # The same answer for every address, so nobody can test which ones exist
            flash("If that email has an account, a link to choose a new password is on its way.")
            return redirect(url_for("login"))
        return render_template("forgot.html", works=manager.outbox.ready or local, local=local)

    @app.route("/reset/<token>", methods=["GET", "POST"])
    def reset(token):
        """The page behind that link."""
        try:
            email, print_then = reset_links.loads(token, max_age=RESET_SECONDS)
        except BadSignature:  # also when it is too old
            email = print_then = None
        row = db.one("SELECT password FROM users WHERE email=? ORDER BY id", (email,))
        if not row or fingerprint(row) != print_then:
            flash("That link no longer works. Ask for a new one.")
            return redirect(url_for("forgot"))
        if request.method == "POST":
            password = request.form.get("password", "")
            if len(password) >= 6:
                set_password(email, password)
                session.clear()
                flash("Password changed. Log in with the new one.")
                return redirect(url_for("login"))
            flash("The password needs at least 6 characters.")
        return render_template("reset.html")

    def set_password(email, password):
        """For every account of this person, because they share one password."""
        db.execute("UPDATE users SET password=? WHERE email=?",
                   (generate_password_hash(password), email))

    @app.post("/switch")
    @login_required()
    def switch(user):
        """Opens another account of the same person, such as their donor account."""
        account = accounts_of(user).get(request.form.get("role"))
        if not account:
            abort(403)
        session.clear()
        session["uid"] = account
        return redirect(url_for("dashboard"))

    @app.post("/logout")
    def logout():
        """Forgets who was logged in."""
        session.clear()
        return redirect(url_for("welcome"))

    # ---------- Helpers that read from the database ----------

    # The start of every request query. It adds the hospital (h), the person who asked (q),
    # how many donors were alerted, found and have given, and the names of the donors who
    # accepted. "mine" is this user's own part: 0 = accepted, 1 = donated, empty = neither.
    BASE = ("SELECT r.*, h.name hospital, h.phone hospital_phone, h.lat, h.lng, "
            "q.name requester, q.phone requester_phone, "
            "(SELECT COUNT(*) FROM matches a WHERE a.request_id=r.id) alerted, "
            "(SELECT COUNT(*) FROM donations f WHERE f.request_id=r.id) found, "
            "(SELECT COUNT(*) FROM donations g WHERE g.request_id=r.id AND g.done=1) given, "
            "(SELECT group_concat(d.name, ', ') FROM donations n JOIN users d "
            "ON d.id=n.donor_id WHERE n.request_id=r.id) donor, "
            "mine.done mine, mine.slot slot "
            "FROM requests r JOIN users h ON h.id=r.hospital_id "
            "LEFT JOIN users q ON q.id=r.requester_id "
            "LEFT JOIN donations mine ON mine.request_id=r.id AND mine.donor_id=? ")
    NEWEST_FIRST = "ORDER BY r.created DESC, r.id DESC"

    def request_rows(user, rest, args=()):
        """Runs a request query. Donors see their own part of a request: it counts as
        accepted or completed as soon as that is true for them."""
        rows = [dict(row) for row in db.query(BASE + rest, (user.id, *args))]
        if user.role == "donor":
            for row in rows:
                # Donors never see the names of other donors
                row["donor"] = user.name if row["mine"] is not None else None
                if row["mine"] == 1:
                    row["state"] = "Fulfilled"
                elif row["mine"] == 0 and row["state"] == "Open":
                    row["state"] = "Matched"
        return rows

    def requests_for(user):
        """The requests this user may see, newest first."""
        if user.role == "donor":
            # Requests they were alerted about: still open, or accepted by them
            return request_rows(
                user, "JOIN matches m ON m.request_id=r.id WHERE m.donor_id=? "
                "AND (r.state='Open' OR mine.done IS NOT NULL) " + NEWEST_FIRST, (user.id,))
        if user.role == "hospital":
            return request_rows(user, "WHERE r.hospital_id=? " + NEWEST_FIRST, (user.id,))
        return request_rows(user, NEWEST_FIRST)  # an admin sees everything

    def asked_by(user):
        """Blood this user asked another hospital for."""
        rows = request_rows(user, "WHERE r.requester_id=? ORDER BY r.id DESC", (user.id,))
        if user.role == "hospital":
            for row in rows:
                row["donor"] = None  # only the hospital that confirms sees the donors
        return rows

    def inbox_for(user):
        """The user's six newest alerts."""
        # Every alert is saved twice, as an SMS and as an email. Show it once.
        return db.query("SELECT * FROM inbox WHERE user_id=? AND channel LIKE 'SMS%' "
                        "ORDER BY id DESC LIMIT 6", (user.id,))

    def days_to_wait(donor):
        """Days until this donor may donate again. 0 means they can donate now."""
        if not donor.last_donation:
            return 0
        days_rested = (date.today() - donor.last_donation).days
        return max(0, DONATION_GAP_DAYS - days_rested)

    def why_not_ready(donor):
        """The reason a donor cannot give today, or an empty text if they can."""
        if not donor.available:
            return "Alerts turned off"
        if days_to_wait(donor):
            next_date = donor.last_donation + timedelta(days=DONATION_GAP_DAYS)
            return f"Resting until {next_date.strftime('%d %b %Y')}"
        return ""

    # ---------- Dashboard: each role has its own ----------

    def donor_figures(user):
        """What only a donor's dashboard shows."""
        wait = days_to_wait(user)

        # Their own requests for blood that are still going on
        asked = [r for r in asked_by(user) if r["state"] in ("Pending", "Open", "Matched")]

        # The patient groups this donor can give to
        helps = [group for group in BLOOD_GROUPS if user.blood_group in COMPATIBLE[group]]

        # The first badge they have not earned yet, or None if they have them all
        next_badge = None
        for name, needed in (("Bronze", 1), ("Silver", 5), ("Gold", 10)):
            if user.donations < needed:
                next_badge = (name, needed)
                break

        rank = None
        for donor in insights.leaderboard():
            if donor["id"] == user.id:
                rank = donor["rank"]

        # How much of the waiting time has passed, in percent
        ready_percent = round(100 * (DONATION_GAP_DAYS - wait) / DONATION_GAP_DAYS)
        return dict(wait=wait, asked=asked, helps=helps, ready=ready_percent,
                    next_badge=next_badge, rank=rank)

    def hospital_figures(user):
        """What only a hospital's dashboard shows."""
        return dict(trend=insights.trend(hospital_id=user.id),
                    report=insights.report(30, user.id), totals=insights.totals())

    def admin_figures():
        """What only the admin's dashboard shows."""
        return dict(hospitals=insights.hospitals(), trend=insights.trend(),
                    totals=insights.totals(), report=insights.report(30))

    @app.route("/dashboard")
    @login_required()
    def dashboard(user):
        """The home page after logging in. user.dashboard is the template of their role."""
        data = dict(requests=requests_for(user), inbox=inbox_for(user), tab="home",
                    supply=insights.supply())
        if user.role == "donor":
            manager.remind_rested(user.id)
            data.update(donor_figures(user))
        elif user.role == "hospital":
            data.update(hospital_figures(user))
        elif user.role == "admin":
            data.update(admin_figures())
        return render_template(user.dashboard, **data)

    # ---------- Pages. "tab" tells the menu which item to highlight ----------

    @app.route("/find")
    @login_required()
    def find(user):
        """The donor search. Hospitals and admins also see donors who cannot give today."""
        donors = []
        for donor in manager.donors():
            if user.role == "donor" and not ready(donor):
                continue  # why someone cannot donate is not for other donors to see
            # No phone numbers here: they are shared only after a match
            donors.append(dict(name=donor.name, group=donor.blood_group, city=donor.city,
                               donations=donor.donations, ready=ready(donor),
                               reason=why_not_ready(donor)))
        return render_template("find.html", donors=donors, compatible=COMPATIBLE,
                               tab="find")

    @app.route("/map")
    @login_required()
    def map_page(user):
        """Hospitals and what they need, on a map."""
        places = {row["id"]: dict(
            name=row["name"], city=row["city"], exact=row["lat"] is not None, needs=[],
            at=[row["lat"], row["lng"]] if row["lat"] is not None else CITIES[row["city"]])
            for row in db.query("SELECT id, name, city, lat, lng FROM users "
                                "WHERE role='hospital' AND verified=1 ORDER BY name")}
        visible = {r["id"] for r in requests_for(user)}
        for r in request_rows(user, "WHERE r.state='Open' " + NEWEST_FIRST):
            if r["hospital_id"] in places:
                places[r["hospital_id"]]["needs"].append(dict(
                    group=r["blood_group"], units=r["units"] - r["found"],
                    critical=r["urgency"] == "Critical",
                    id=r["id"] if r["id"] in visible else None))
        cities = [city for city in insights.cities() if city["donors"]]
        return render_template("map.html", places=list(places.values()), cities=cities,
                               tab="map")

    @app.route("/request/<int:rid>")
    @login_required()
    def track(user, rid):
        """One request, step by step."""
        # Look only through requests this user may see, so nobody can open
        # someone else's request by guessing its number
        row = None
        for r in requests_for(user) + asked_by(user):
            if r["id"] == rid:
                row = r
                break
        if row is None:
            abort(404)
        # Donors must not see who else was alerted, nor who did what. The same goes
        # for a hospital that asked another one.
        asker = user.id == row["requester_id"]
        candidates = insights.candidates(row) if user.role != "donor" and not asker else []
        log = history.log_for(rid) if user.role != "donor" and not asker else []
        return render_template("track.html", r=row, candidates=candidates, log=log,
                               can_undo=history.can_undo(user, rid),
                               undo_minutes=UNDO_MINUTES, slots=free_slots(),
                               site=site_url(),
                               tab="ask" if asker and user.role == "donor" else "activity")

    @app.route("/alert/<int:alert_id>")
    @login_required()
    def open_alert(user, alert_id):
        """A click on an alert opens the request it is about."""
        # Only your own alerts, so nobody can try other people's numbers
        alert = db.one("SELECT request_id FROM inbox WHERE id=? AND user_id=?",
                       (alert_id, user.id))
        if not alert:
            abort(404)
        visible = [r["id"] for r in requests_for(user) + asked_by(user)]
        if alert["request_id"] in visible:
            return redirect(url_for("track", rid=alert["request_id"]))
        if alert["request_id"]:
            # For example, another donor accepted first
            flash("That request no longer needs you. Here are your current requests.")
        return redirect(url_for("activity"))

    @app.route("/activity")
    @login_required()
    def activity(user):
        """The full list of requests, with filters."""
        rows = requests_for(user)
        if user.role == "hospital":  # also what it asked other hospitals for
            rows = sorted(rows + asked_by(user), key=lambda r: (r["created"], r["id"]), reverse=True)
        return render_template("activity.html", requests=rows,
                               inbox=inbox_for(user), tab="activity")

    @app.route("/profile")
    @login_required()
    def profile(user):
        """The user's details, and a donor's past donations."""
        history = []
        if user.role == "donor":
            history = [r for r in requests_for(user) if r["mine"] == 1]
        return render_template("profile.html", history=history, tab="me")

    @app.route("/heroes")
    @login_required()
    def heroes(user):
        """The donor leaderboard."""
        return render_template("heroes.html", board=insights.leaderboard(),
                               totals=insights.totals(), tab="heroes")

    @app.route("/guide")
    def guide():
        """Who can give blood to whom."""
        return render_template("guide.html", compatible=COMPATIBLE, tab="guide")

    @app.route("/eligibility")
    def eligibility():
        """For donors, and for visitors who are thinking of becoming one."""
        user = current_user()
        if user and user.role != "donor":
            abort(403)
        return render_template("eligibility.html", gap=DONATION_GAP_DAYS,
                               wait=days_to_wait(user) if user else 0, tab="eligibility")

    @app.route("/reports")
    @login_required("hospital", "admin")
    def reports(user):
        """Charts for 7, 30 or 90 days. A hospital sees only its own requests."""
        days = request.args.get("days", "30")
        days = int(days) if days in ("7", "30", "90") else 30  # ignore other values
        mine = user.id if user.role == "hospital" else None
        return render_template("reports.html", report=insights.report(days, mine),
                               trend=insights.trend(days, mine),
                               donor_cities=insights.donors_by_city(), tab="reports")

    @app.route("/hospitals")
    @login_required("admin")
    def hospitals(user):
        """Where the admin verifies or stops hospitals."""
        return render_template("hospitals.html", hospitals=insights.hospitals(),
                               tab="hospitals")

    @app.route("/certificate")
    @login_required("donor")
    def certificate(user):
        """A thank-you certificate the donor can print."""
        return render_template("certificate.html", today=date.today(), tab="me")

    @app.route("/export.csv")
    @login_required()
    def export(user):
        """Downloads the user's requests as a spreadsheet file."""
        def safe(value):
            """Stops a spreadsheet from running a name as a formula."""
            text = "" if value is None else str(value)
            if text[:1] in ("=", "+", "-", "@"):
                return "'" + text
            return text

        out = io.StringIO()  # a file kept in memory
        writer = csv.writer(out)
        writer.writerow(["Request", "Blood group", "Units", "Urgency", "Hospital",
                         "City", "Status", "Donor", "Posted"])
        for r in requests_for(user):
            values = [r["id"], r["blood_group"], r["units"], r["urgency"], r["hospital"],
                      r["city"], status(r["state"]), r["donor"], r["created"]]
            writer.writerow([safe(value) for value in values])
        return Response(out.getvalue(), mimetype="text/csv", headers={
            "Content-Disposition": "attachment; filename=lifelink-requests.csv"})

    # ---------- Data for the JavaScript, sent as JSON ----------

    @app.route("/api/live")
    @login_required()
    def live(user):
        """The header asks for this every 15 seconds, for the alerts and search."""
        inbox = [dict(id=m["id"], message=m["message"], when=when(m["created"]))
                 for m in inbox_for(user)]
        visible = asked_by(user) + requests_for(user)
        found = [dict(id=r["id"], group=r["blood_group"], city=r["city"],
                      state=status(r["state"]), hospital=r["hospital"])
                 for r in visible[:50]]
        return jsonify(user=user.id, inbox=inbox, requests=found)

    @app.route("/api/preview")
    @login_required("hospital")
    def preview(user):
        """Who would be alerted by the request being typed. Nothing is saved."""
        group = request.args.get("group")
        city = request.args.get("city")
        urgency = request.args.get("urgency")
        strategy = request.args.get("strategy")
        if (group not in BLOOD_GROUPS or city not in CITIES
                or urgency not in URGENCY or strategy not in STRATEGIES):
            abort(400)
        return jsonify(insights.preview(user, group, city, urgency, strategy))

    # ---------- Making a request ----------

    @app.route("/new")
    @login_required("hospital")
    def request_form(user):
        """The hospital's request form. A link may fill in the group and city."""
        group = request.args.get("group")
        city = request.args.get("city")
        # Every verified hospital: the user's own first, then the ones in the same city
        places = db.query("SELECT id, name, city, lat, lng FROM users WHERE role='hospital' AND "
                          "(verified=1 OR id=?) ORDER BY id<>?, city<>?, city, name",
                          (user.id, user.id, user.city))
        return render_template("new_request.html", urgency=URGENCY, places=places,
                               strategies=STRATEGIES, tab="new",
                               picked=group if group in BLOOD_GROUPS else "A+",
                               picked_city=city if city in CITIES else user.city)

    @app.post("/requests")
    @login_required("hospital")
    def new_request(user):
        """The hospital submitted its request form."""
        form = request.form
        hospital_id = number(form.get("hospital", "")) or user.id
        if hospital_id != user.id:
            return ask_other_hospital(user, hospital_id)
        try:
            command = CreateRequest(
                manager, user, blood_group=form.get("blood_group"), city=form.get("city"),
                urgency=form.get("urgency"), units=number(form.get("units", "")),
                strategy=form.get("strategy"))
            matched = history.run(command)
        except InvalidAction as error:
            flash(str(error))  # flash shows a short message on the next page
            return redirect(url_for("request_form"))
        count = len(matched)
        flash(f"Request posted. {count} donor{'' if count == 1 else 's'} notified.")
        return redirect(url_for("track", rid=command.request_id))

    def ask_other_hospital(user, hospital_id):
        """The hospital chose another one. That one must confirm, as with a donor's request,
        so nobody can alert donors in the name of somebody else."""
        form = request.form
        try:
            if not user.verified:
                raise InvalidAction("An admin must verify your hospital first")
            command = AskForBlood(
                manager, user, hospital_id=hospital_id, blood_group=form.get("blood_group"),
                urgency=form.get("urgency"), units=number(form.get("units", "")),
                patient=form.get("patient", ""))
            history.run(command)
        except InvalidAction as error:
            flash(str(error))
            return redirect(url_for("request_form"))
        flash("Request sent. The hospital has been asked to confirm it.")
        return redirect(url_for("track", rid=command.request_id))

    @app.route("/ask")
    @login_required("donor")
    def ask_form(user):
        """The donor's form, for when they need blood themselves."""
        # Verified hospitals, with the ones in the donor's own city first
        places = db.query("SELECT id, name, city, lat, lng FROM users WHERE role='hospital' AND "
                          "verified=1 ORDER BY city<>?, city, name", (user.city,))
        return render_template("ask.html", asked=asked_by(user), places=places,
                               city_spots=CITIES, urgency=URGENCY, tab="ask")

    @app.post("/ask")
    @login_required("donor")
    def ask(user):
        """The donor submitted that form. The hospital must confirm it first."""
        form = request.form
        try:
            command = AskForBlood(
                manager, user, hospital_id=number(form.get("hospital", "")),
                blood_group=form.get("blood_group"), urgency=form.get("urgency"),
                units=number(form.get("units", "")), patient=form.get("patient", ""))
            history.run(command)
        except InvalidAction as error:
            flash(str(error))
            return redirect(url_for("ask_form"))
        flash("Request sent. The hospital has been asked to confirm it.")
        return redirect(url_for("track", rid=command.request_id))

    # ---------- Changing a request: accept, confirm, complete, cancel, undo ----------
    # The Command pattern. request_action() makes a command, run() gives it to the history.

    def run(command, done):
        """Runs a command, then shows the request."""
        return attempt(lambda: history.run(command), command.request_id, done)

    def attempt(action, rid, done):
        """Tries an action, then shows the result or the reason it was refused."""
        try:
            action()
        except InvalidAction as error:
            flash(str(error))
            return redirect(url_for("dashboard"))
        flash(done)
        return redirect(url_for("track", rid=rid))

    @app.post("/requests/<int:rid>/<action>")
    @login_required()
    def request_action(user, rid, action):
        """Handles every button on a request, such as /requests/5/accept."""
        # Which donor the button is about. Donors can only mean themselves.
        donor_id = (user.id if user.role == "donor"
                    else number(request.form.get("donor", "")) or None)
        if action == "accept" and user.role == "donor":
            return run(AcceptRequest(manager, user, rid),
                       "Request accepted. Now choose when you will come.")
        if action == "time" and user.role == "donor":
            return run(PickTime(manager, user, rid, request.form.get("slot", "")),
                       "Time saved. The hospital has been notified.")
        if action == "drop":
            return run(DropDonor(manager, user, rid, donor_id),
                       "Donor taken off. The other donors have been asked again.")
        if action == "confirm" and user.role == "hospital":
            return run(ConfirmRequest(manager, user, rid),
                       "Request confirmed. It is now open to donors.")
        if action == "fulfil" and user.role in ("hospital", "admin"):
            return run(FulfilRequest(manager, user, rid, donor_id),
                       "The donation is recorded.")
        if action == "cancel":  # the manager checks that it is theirs to cancel
            return run(CancelRequest(manager, user, rid), "Request closed.")
        if action == "undo":  # the history checks that it was their own action
            return attempt(lambda: history.undo(user, rid), rid,
                           "Your last action was undone.")
        abort(403)

    # ---------- Settings ----------

    @app.post("/availability")
    @login_required("donor")
    def availability(user):
        """Turns a donor's alerts on or off."""
        db.execute("UPDATE users SET available=? WHERE id=?",
                   (int(not user.available), user.id))
        flash("You are marked as unavailable." if user.available
              else "You are marked as available.")
        # Go back to the page where the button was pressed
        came_from_home = request.form.get("back") == "home"
        return redirect(url_for("dashboard" if came_from_home else "profile"))

    @app.post("/location")
    @login_required("hospital")
    def location(user):
        """Saves the exact location of a hospital, so donors can find the nearest one.
        It comes from the device, or as "24.8921, 67.0743" copied from Google Maps."""
        lat, lng = request.form.get("lat", ""), request.form.get("lng", "")
        if "spot" in request.form:
            pair = re.fullmatch(r"\s*\(?(-?\d+\.\d+)\s*,\s*(-?\d+\.\d+)\)?\s*",
                                request.form["spot"])
            if not pair:
                flash("Copy the two numbers from Google Maps, such as 24.8921, 67.0743.")
                return redirect(url_for("profile"))
            lat, lng = pair.groups()
        try:
            lat, lng = float(lat), float(lng)
        except ValueError:
            abort(400)
        if not (-90 <= lat <= 90 and -180 <= lng <= 180):
            abort(400)
        # Catches a location that was saved from somewhere else by mistake
        if km_between((lat, lng), CITIES[user.city]) > PIN_LIMIT_KM:
            flash(f"That is too far from {user.city}. Check the location and try again.")
        else:
            db.execute("UPDATE users SET lat=?, lng=? WHERE id=?",
                       (round(lat, 5), round(lng, 5), user.id))
            flash("Location saved. Donors nearby can now find your hospital.")
        return redirect(url_for("request_form" if request.form.get("back") == "new" else "profile"))

    @app.post("/profile")
    @login_required()
    def edit_profile(user):
        """Changes the details of an account."""
        name = " ".join(request.form.get("name", user.name).split())
        city = request.form.get("city", user.city)
        phone = request.form.get("phone", "").strip()
        if user.role == "hospital":
            # The admin verified this name and city, so they stay as they are
            name, city = user.name, user.city
        if not 1 <= len(name) <= 80 or city not in CITIES or len(phone) > 30:
            flash("Fill in your name and city.")
        else:
            db.execute("UPDATE users SET name=?, city=?, phone=? WHERE id=?",
                       (name, city, phone, user.id))
            flash("Your details are saved.")
        return redirect(url_for("profile"))

    @app.post("/password")
    @login_required()
    def change_password(user):
        """Changes the password of someone who knows the current one."""
        row = db.one("SELECT email, password FROM users WHERE id=?", (user.id,))
        new = request.form.get("new", "")
        name = f"password:{user.id}"
        if limit.blocked({name: 5}):
            flash(f"Too many wrong tries. Wait {MINUTES} minutes, or choose a new password.")
        elif not check_password_hash(row["password"], request.form.get("current", "")):
            limit.add(name)
            flash("The current password is wrong.")
        elif len(new) < 6:
            flash("The password needs at least 6 characters.")
        else:
            limit.clear(name)
            set_password(row["email"], new)
            flash("Password changed.")
        return redirect(url_for("profile"))

    @app.route("/cron/daily")
    def daily():
        """Vercel opens this once a day (see vercel.json). It proves who it is with a secret."""
        secret = os.environ.get("CRON_SECRET")
        given = request.headers.get("Authorization", "")
        if not secret or not hmac.compare_digest(given.encode(), f"Bearer {secret}".encode()):
            abort(404)
        return jsonify(reminded=manager.remind_rested())

    @app.post("/verify/<int:hid>")
    @login_required("admin")
    def verify(user, hid):
        """Verifies a hospital, or stops it posting new requests."""
        on = request.form.get("stop") is None  # the Stop button sends "stop"
        db.execute("UPDATE users SET verified=? WHERE id=? AND role='hospital'", (int(on), hid))
        flash("Hospital verified. It can now post requests." if on
              else "Hospital stopped. It can no longer post new requests.")
        return redirect(url_for("hospitals"))

    return app
