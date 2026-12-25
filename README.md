# LifeLink

## Run
    pip install -r requirements.txt
    python app.py

Then open http://127.0.0.1:5000 in your browser.
Optional: `python desktop.py` opens the same site in its own window.

## Test mode (login disabled)
Login and sign up are commented out in `app.py`. Use the "Account" menu at the top
of any page to switch accounts. To restore login, uncomment the blocks marked
`LOGIN DISABLED` in `app.py`, remove the `/as/<account>` route, and link to `/login` and
`/register` again in `base.html`, `welcome.html` and `index.html`.
Do not put the app online in test mode: anyone could use the admin account.

## Demo accounts (password when login is restored: demo123)
| Role | Email |
|---|---|
| Admin | admin@demo.test |
| Hospital (verified) | hospital@demo.test |
| Hospital (not verified) | clinic@demo.test |
| Donor (O-, Karachi) | donor@demo.test |

## Viva demo (3 minutes)
1. Choose an account on the home page, then open "Our story" in the menu for the parallax scroll.
2. Choose Hospital under "Account", open Find donors and click blood groups on the wheel (Strategy and compatibility).
   Then post a Critical A+ request in Karachi.
3. Switch to Donor, check the alert, view the request, press "Accept request".
4. Switch back to Hospital, view the request, press "Mark fulfilled".
5. Open "Our story": scene 4 and the counters have changed.

Delete lifelink.db to reset the demo data.

## Features
- A home page per role showing what to do next; statistics for the admin
- Donor search with a blood wheel and city filter
- Live preview of who will be alerted before a request is posted (`/api/preview`)
- Alert bell, quick search (Ctrl+K), dark mode, activity filters and CSV export
- Donor leaderboard, compatibility chart, eligibility check and printable donor certificate
- Sample activity: choose Admin, then "Load sample data" (fictional)

## Folders
    app.py              routes
    lifelink/patterns/  the design patterns
    lifelink/manager.py Singleton and business logic
    lifelink/insights.py figures for dashboards, map and leaderboard
    templates/, static/ interface and parallax
    docs/               report and UML diagrams
    tests/              automated tests
