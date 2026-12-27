# LifeLink

## Run
    pip install -r requirements.txt
    python app.py

Then open http://127.0.0.1:5000 in your browser.
Optional: `python desktop.py` opens the same site in its own window.

## Accounts
A new database is empty. `python seed.py` asks for an email and password, and creates an admin,
a hospital and a donor account that share them. Log in once, then change between the three with
the "Account" menu on the left.

Other donors and hospitals can sign up on the site. The admin must verify a new hospital before
it can post requests.

## Features
- A dashboard per role: key numbers, what to do next, and charts
- Reports for hospitals and admins (7, 30 or 90 days) with printing and CSV
- Hospitals page where the admin verifies or stops hospitals
- Undo for 10 minutes after accepting, completing or closing a request, and an action log for hospitals and admins
- Donors can ask for blood too: the hospital treating the patient confirms, then donors are alerted
- Donor search with a blood wheel and city filter
- Live preview of who will be alerted before a request is posted (`/api/preview`)
- Notification bar at the top with the newest alert (click an alert to open its request), quick search (Ctrl+K), dark mode, activity filters and CSV export
- Donor leaderboard, compatibility chart, "Can I donate?" check (donors only) and printable donor certificate

## Folders
    app.py              routes
    lifelink/patterns/  the design patterns
    lifelink/manager.py business logic
    lifelink/insights.py figures for dashboards and leaderboard
    templates/, static/ interface and parallax
    docs/               report and UML diagrams
    tests/              automated tests
