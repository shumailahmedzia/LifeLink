# LifeLink

## Run
    pip install -r requirements.txt
    python app.py

Then open http://127.0.0.1:5000 in your browser.
Optional: `python desktop.py` opens the same site in its own window.

## Logging in
"Open app" leads to log in, sign up and the demo accounts. Donors and hospitals can sign
up; a new hospital must be verified by the admin first.

For quick testing, the demo accounts also open without a password, from the start page and the
"Demo account" menu. Before putting the app online, remove `TEST_ACCOUNTS`, the `/as/<account>`
route and the links to it in `base.html`, `welcome.html` and `index.html`, and change the demo
passwords. Otherwise anyone could use the admin account.

## Demo accounts (password: demo123)
| Role | Email |
|---|---|
| Admin | admin@demo.test |
| Hospital (verified) | hospital@demo.test |
| Hospital (not verified) | clinic@demo.test |
| Hospital in Lahore (sample data) | lahore@demo.test |
| Donor (O-, Karachi) | donor@demo.test |

## Viva demo (3 minutes)
1. The site opens on "Our story": scroll through the parallax scenes, then press "Open app".
2. Choose Hospital, open Find donors and click blood groups on the wheel (Strategy and compatibility).
   Then post a Critical A+ request in Karachi.
3. Switch to Donor, check the alert, view the request, press "Accept request".
4. Switch back to Hospital, view the request, press "Mark as completed".
5. Open "Our story": scene 4 and the counters have changed.

Delete lifelink.db to reset the demo data.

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
- Sample data (fictional) is added once, the first time `python app.py` runs

## Folders
    app.py              routes
    lifelink/patterns/  the design patterns
    lifelink/manager.py business logic
    lifelink/insights.py figures for dashboards and leaderboard
    templates/, static/ interface and parallax
    docs/               report and UML diagrams
    tests/              automated tests
