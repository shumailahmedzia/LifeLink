# LifeLink

## Run
    pip install -r requirements.txt
    python app.py

Then open http://127.0.0.1:5000 in your browser.
Optional: `python desktop.py` opens the same site in its own window. It needs
`pip install -r requirements-desktop.txt`.

## Accounts
A new database is empty. `python seed.py` asks for an email and password, and creates an admin,
a hospital and a donor account that share them. Log in once, then change between the three with
the "Account" menu on the left.

`python add_admin.py` adds one more admin. It asks for the email and password too.

Other donors and hospitals can sign up on the site. The admin must verify a new hospital before
it can post requests.

## Putting it online (Vercel and Turso)
On your computer the data is in `lifelink.db`. Vercel cannot keep files, so online the data is
in a Turso database. These settings go in Vercel under Settings > Environment Variables:

| Name | Value |
|---|---|
| TURSO_DATABASE_URL | the address of the database, `libsql://...` |
| TURSO_AUTH_TOKEN | a token for that database |
| LIFELINK_SECRET | a long random text: `python -c "import secrets; print(secrets.token_hex(32))"` |

Optional settings:

| Name | Value |
|---|---|
| LIFELINK_MAIL_USER | the email address that sends the alerts |
| LIFELINK_MAIL_PASSWORD | its password. For Gmail: an "app password", not your normal one |
| CRON_SECRET | a long random text. Vercel then sends the daily "you can donate again" reminders |
| LIFELINK_URL | your own address, such as `https://example.com`, for links in emails |

Without the first two, alerts are only shown on the site, and nobody can ask for a new password.
For another provider than Gmail, also set LIFELINK_MAIL_HOST and LIFELINK_MAIL_PORT. Gmail sends
about 500 emails a day, so a bigger site needs an email service.

Never put them in the code. Then run `python seed.py` on your computer and give it the address
and the token, to create your accounts online. After that, Vercel updates the site by itself
each time `main` changes on GitHub.

## Features
- A dashboard per role: key numbers, what to do next, and charts
- Reports for hospitals and admins (7, 30 or 90 days) with printing and CSV
- Hospitals page where the admin verifies or stops hospitals
- Undo for 10 minutes after accepting, completing or closing a request, and an action log for hospitals and admins
- Several donors per request, one for each unit, with progress. A donor picks a time or drops out
- Real email alerts, a link for a new password, and a limit on wrong passwords
- A reminder when a donor's 90 days of rest are over
- Map of hospitals and what they need (Leaflet and OpenStreetMap)
- Share a request on WhatsApp, without the patient's name
- English and Urdu. The Urdu texts are in `lifelink/urdu_words.py`
- Donors can ask for blood too: the hospital treating the patient confirms, then donors are alerted
- "Find the nearest hospital" when asking for blood. A hospital saves its exact location once, on its profile, or pastes it from Google Maps
- Donor search with a blood wheel and city filter
- Live preview of who will be alerted before a request is posted (`/api/preview`)
- Notification bar at the top with the newest alert (click an alert to open its request), quick search (Ctrl+K), dark mode, activity filters and CSV export
- Donor leaderboard, compatibility chart, "Can I donate?" check (donors only) and printable donor certificate

## Folders
    app.py              starts the site
    lifelink/web.py     routes
    lifelink/db.py      the database file (turso.py: the same, but online)
    lifelink/patterns/  the design patterns
    lifelink/manager.py business logic
    lifelink/mail.py    real emails
    lifelink/urdu.py    the Urdu version of the pages
    lifelink/insights.py figures for dashboards and leaderboard
    templates/, static/ interface and landing page
    docs/               report, UML diagrams and CODE_GUIDE.md, which explains all the code
    tests/              automated tests
