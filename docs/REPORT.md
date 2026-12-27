# LifeLink: Blood Donation Network
Software Design and Architecture project. Team: ______ and ______

## 1. Problem
Families and hospitals often search for donors through calls and chat groups.
This is slow, and it is hard to know who is compatible, nearby and available.

## 2. Solution
A web system where verified hospitals post requests, eligible donors are
alerted, and each request is tracked until it is fulfilled.

## 3. Functional requirements
1. Donors and hospitals register and log in.
2. An admin verifies hospitals and removes fake requests.
3. A verified hospital posts a request (group, city, urgency, units).
4. A donor can ask for blood for themselves or a relative. The hospital treating
   the patient must confirm the need before any donor is alerted.
5. The system finds compatible, eligible donors and alerts them.
6. A matched donor accepts; the hospital marks it fulfilled or cancels.
7. Donors set availability and see their donation count and badge.
8. Users find compatible donors with the blood wheel and city filter.
9. Each request has a tracking screen; its route map is an illustration, not GPS.
10. A user can undo their last accept, complete or cancel for 10 minutes. Every
    action is logged for the hospital and the admin.

## 4. Non-functional requirements
- Security: hashed passwords, role checks, CSRF tokens.
- Maintainability: each pattern in its own module.
- Usability: works on desktop and mobile; respects reduced-motion settings.

## 5. Architecture
Layered MVC:
- View: Jinja templates, CSS, JavaScript
- Controller: Flask routes (web.py)
- Domain: patterns, models, RequestManager
- Data: SQLite (db.py), or Turso when the site is online (turso.py)

## 6. Design patterns
| Pattern | File | Problem solved | Benefit |
|---|---|---|---|
| Factory Method | factory.py | Creating different user roles | Add a role without changing callers |
| State | state.py | Rules differ per request status | No long if/else chains |
| Strategy | strategy.py | Several matching methods | Chosen at run time |
| Chain of Responsibility | chain.py | Several eligibility checks | Checks can be added or reordered |
| Adapter | adapter.py | SMS and mail APIs differ | One send() interface |
| Command | command.py | Actions must be logged and mistakes undone | Each action is an object that can be run, logged and undone |

## 7. Diagrams
![Use case](diagrams/use_case.png)
![Class](diagrams/class.png)
![Sequence](diagrams/sequence.png)
![State](diagrams/state.png)

## 8. Testing
24 automated tests cover the patterns, a full request journey, the app screens,
access control and form protection.
Run: `python -m unittest discover -s tests`

## 9. Limitations and future work
- SMS and email are simulated.
- A donor can only ask for blood at a verified hospital, and must wait for it to confirm.
- Blood rules are simplified (red cells only, 90-day gap as an example value).
- The app counts one donor per request, even if several units are asked for.
- Future: real messaging, several donors per request, blood bank stock, donation camps.
