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
4. The system finds compatible, eligible donors and alerts them.
5. A matched donor accepts; the hospital marks it fulfilled or cancels.
6. Donors set availability and see their donation count and badge.
7. Users find compatible donors with the blood wheel and city filter.
8. Each request has a tracking screen; its route map is an illustration, not GPS.

## 4. Non-functional requirements
- Security: hashed passwords, role checks, CSRF tokens.
- Maintainability: each pattern in its own module.
- Usability: works on desktop and mobile; respects reduced-motion settings.

## 5. Architecture
Layered MVC:
- View: Jinja templates, CSS, JavaScript
- Controller: Flask routes (app.py)
- Domain: patterns, models, RequestManager
- Data: SQLite (db.py)

## 6. Design patterns
| Pattern | File | Problem solved | Benefit |
|---|---|---|---|
| Factory Method | factory.py | Creating different user roles | Add a role without changing callers |
| Singleton | manager.py | One coordinator for requests | Single lock and entry point |
| Observer | observer.py | Telling users about changes | Request does not know who listens |
| State | state.py | Rules differ per request status | No long if/else chains |
| Strategy | strategy.py | Several matching methods | Chosen at run time |
| Chain of Responsibility | chain.py | Several eligibility checks | Checks can be added or reordered |
| Adapter | adapter.py | SMS and mail APIs differ | One send() interface |

## 7. Diagrams
![Use case](diagrams/use_case.png)
![Class](diagrams/class.png)
![Sequence](diagrams/sequence.png)
![State](diagrams/state.png)

## 8. Testing
9 automated tests cover the patterns, a full request journey, the app screens,
access control and form protection.
Run: `python -m unittest discover -s tests`

## 9. Limitations and future work
- SMS and email are simulated.
- Blood rules are simplified (red cells only, 90-day gap as a demo value).
- The demo counts one donor per request, even if several units are asked for.
- Future: real messaging, several donors per request, blood bank stock, donation camps.
