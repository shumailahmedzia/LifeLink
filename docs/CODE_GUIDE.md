# LifeLink code guide

This guide explains how the code works. [REPORT.md](REPORT.md) explains what the project is for.

**Contents:** [1. The idea](#1-the-idea) · [2. The layers](#2-the-layers) ·
[3. What happens on a visit](#3-what-happens-on-a-visit) · [4. The database](#4-the-database) ·
[5. The six patterns](#5-the-six-design-patterns) · [6. One request from start to end](#6-one-request-from-start-to-end) ·
[7. The other Python files](#7-the-other-python-files) · [8. The front end](#8-the-front-end) ·
[9. Security](#9-security) · [10. Questions you may be asked](#10-questions-you-may-be-asked)

---

## 1. The idea

A hospital needs blood. LifeLink finds donors who are compatible, rested and close enough, and
alerts them. Donors accept, pick a time and come. The hospital marks each donation as done.

There are three kinds of user:

| Role | Can do |
|---|---|
| Donor | accept requests, pick a time, drop out, ask for blood for a patient |
| Hospital | post requests, confirm what donors ask for, mark donations as done |
| Admin | verify or stop hospitals, see every request |

## 2. The layers

Each layer only uses the layers below it.

```
VIEW         templates/ and static/      what people see (HTML, CSS, JavaScript)
   |
CONTROLLER   lifelink/web.py             reads the form, calls the logic, picks a page
   |
DOMAIN       lifelink/manager.py         the rules: what may happen to a request
             lifelink/models.py          BloodRequest, the main object
             lifelink/patterns/          the six design patterns
             lifelink/insights.py        figures for dashboards and reports (only reads)
   |
DATA         lifelink/db.py              SQLite, in the file lifelink.db
             lifelink/turso.py           the same, but online
```

**A good order to read the code:** `app.py`, `constants.py`, `patterns/state.py`, `models.py`,
the other patterns, `manager.py`, and `web.py` last.

## 3. What happens on a visit

`python app.py` opens the database and calls `create_app(db)` in `web.py`, which builds the site.
After that, every visit goes through these steps:

```
Browser
  1. before_request   clear old emails, check the secret form token (CSRF)
  2. login_required   who is this, and may this role open this page?
  3. the route        the function for this address, such as dashboard()
  4. the template     Jinja fills the HTML with the data
  5. after_request    translate to Urdu, send emails, let files be cached
Browser
```

A **route** connects an address to a function:

```python
@app.route("/heroes")          # the address
@login_required()              # any user who is logged in
def heroes(user):              # login_required passes the user in
    return render_template("heroes.html", board=insights.leaderboard(),
                           totals=insights.totals(), tab="heroes")
```

GET means "show me a page". POST means "change something", so every button that changes data
sends a POST form. After a POST the site redirects, so reloading the page does not repeat it.

## 4. The database

The tables are created by `SCHEMA` in `db.py`.

| Table | One row is | Important columns |
|---|---|---|
| `users` | a donor, hospital or admin | `role`, `password` (a hash), `verified`, `last_donation` |
| `requests` | a blood request | `state`, `units`, `version`, `requester_id` (only if a donor asked) |
| `matches` | a donor who was **alerted** | `request_id`, `donor_id` |
| `donations` | a donor who **accepted** | `done` (0 = will come, 1 = has donated), `slot` (the time) |
| `inbox` | one alert | `user_id`, `message`, `request_id` |
| `action_log` | one action by someone | `action`, `change` (what an undo needs, as JSON) |
| `tries` | a recent wrong password | `name`, `tried` |

The difference between `matches` and `donations` matters: many donors are alerted, few accept.

Every value goes into the SQL through a `?`. It is never pasted into the text, which prevents
SQL injection.

## 5. The six design patterns

The top of every file in `lifelink/patterns/` lists which class plays which role.

### Factory Method: `factory.py`
**Problem:** a row from the database must become a `Donor`, `Hospital` or `Admin`.
**Solution:** each role has its own factory, and the caller never names a class.

```python
factory = UserFactory.for_role(role)   # "donor" gives a DonorFactory
return factory.create(**data)          # gives a Donor
```
**Used in:** `RequestManager._to_user()`

### State: `state.py`
**Problem:** what you may do depends on the status. Without the pattern, every method would need
a long `if state == ...`.
**Solution:** each status is a class. `RequestState` refuses everything, and each state allows
only what makes sense.

```
Pending ---> Open <--> Matched ---> Fulfilled
   |           |          |
Declined   Cancelled   Cancelled
```

| State | confirm | accept | fulfil | drop | cancel |
|---|---|---|---|---|---|
| Pending | becomes Open | no | no | no | becomes Declined |
| Open | no | yes, Matched when full | yes | yes | becomes Cancelled |
| Matched | no | no | yes, Fulfilled when all gave | becomes Open | becomes Cancelled |
| Fulfilled, Cancelled, Declined | no | no | no | no | no |

"No" means that an `InvalidAction` error is raised, and its text is shown to the user.
**Used in:** `BloodRequest` (`models.py`), which passes each action to its current state.

### Strategy: `strategy.py`
**Problem:** hospitals want to choose donors in different ways.
**Solution:** each way is a class with its own `rank()`, and the form decides which one is used.

| Form value | Class | Order |
|---|---|---|
| `group` | `ByBloodGroup` | exact group first, then the nearest |
| `city` | `ByCity` | only the same city, exact group first |
| `urgency` | `ByUrgency` | nearest first. Normal: only the first five. Critical: everyone |

The blood check is in the parent's `match()`, so no strategy can skip it.
**Used in:** `RequestManager.find_donors()`

### Chain of Responsibility: `chain.py`
**Problem:** a donor must pass several checks, and we want to know which one failed.
**Solution:** each check is a link that either gives a reason to stop or passes the donor on.

```
RequesterCheck -> AvailabilityCheck -> LastDonationCheck -> DistanceCheck -> eligible
did they ask       alerts on?           90 days of rest?     within 200 km?
for it?                                                      (Critical: 1500 km)
```
**Used in:** `find_donors()`, `accept()`, `_alert_again()` and the live preview

### Adapter: `adapter.py`
**Problem:** the two services have different methods: `send_sms(number, text, ...)` and
`deliver(recipient_id, address, subject, body, ...)`.
**Solution:** an adapter around each one, so both have the same `send(user, message, request_id)`.

```python
for sender in self.senders:                   # an SmsAdapter and an EmailAdapter
    sender.send(user, message, request_id)    # the same call for both
```
**Used in:** `RequestManager._send()`. SMS is simulated. Emails are real when they are set up.

### Command: `command.py`
**Problem:** actions must be logged, and mistakes must be undone.
**Solution:** each action is an object with `execute()` and `undo()`.

```
web.py  -->  CommandHistory.run(command)  -->  command.execute()  -->  RequestManager
client       invoker: runs and logs            command                 receiver: does the work
```

Accept, fulfil and cancel can be undone: only by the person who did it, only if it was the last
action on that request, and only for 10 minutes. The log is in the database, so undo still works
after a restart.
**Used in:** `new_request()`, `ask()` and `request_action()` in `web.py`

## 6. One request from start to end

A hospital in Karachi needs 1 unit of A+, and a donor accepts.

**1. The hospital posts the request** (`POST /requests`)

```
new_request()                      web.py       reads the form
  CreateRequest(...)               command.py   the action becomes an object
  history.run(command)             command.py   runs it, then logs it
    manager.create()               manager.py   checks the values, saves the request as "Open"
      find_donors()                manager.py
        chain.check(...)           chain.py     drops donors who are not eligible
        strategy.match(...)        strategy.py  keeps safe blood, puts donors in order
      INSERT INTO matches          db.py        remembers who was alerted
      _send()                      adapter.py   SMS and email to each donor
```

**2. A donor accepts** (`POST /requests/5/accept`)

```
request_action() -> run() -> history.run(AcceptRequest) -> manager.accept()
    1. was this donor alerted?
    2. are they still eligible?                    Chain
    3. request.accept(donor.id)                    State: 1 of 1 units, so Open -> Matched
    4. save the state, add a row in donations
    5. tell the hospital and the donor             Adapter
```

**3. The donor picks a time** (`/requests/5/time`). It is saved in `donations.slot`, and the
hospital is told.

**4. The hospital marks it as done** (`/requests/5/fulfil`). `done` becomes 1, the donor's count
goes up, their 90 days of rest begin, and the state goes from Matched to Fulfilled.

**What else can happen**

- *A donor drops out:* back to Open, and the other alerted donors are asked again.
- *Several units:* the request stays Open until every unit has its own donor.
- *A donor asks for blood* (`POST /ask`): it starts as Pending, and no donor is alerted until the
  hospital confirms it.
- *A hospital chooses another hospital* on its New request form: the same as above. The other
  hospital must confirm, so nobody can alert donors in its name.

**Two people at the same moment.** Two donors could press Accept for the last unit together.
Two things prevent that:

1. `write_lock` lets one change through at a time, inside one copy of the site.
2. `version` guards against other copies. A save only works when the version is still the one that
   was loaded, otherwise the user is asked to try again. This is called optimistic locking.

## 7. The other Python files

| File | What it does |
|---|---|
| `constants.py` | blood compatibility, cities, state names, the 90-day rest |
| `insights.py` | figures for dashboards, reports and leaderboard. `preview()` uses the real donor search, so the preview matches what happens after posting |
| `limits.py` | counts wrong passwords and blocks for 15 minutes |
| `mail.py` | collects the emails of one page and sends them at the end. A failed email never breaks the page |
| `turso.py` | `TursoDatabase` inherits from `Database` and replaces the methods that talk to the database, so nothing else has to change |
| `urdu.py`, `urdu_words.py` | pages are made in English, and the finished page is translated |
| `seed.py`, `add_admin.py` | create the first accounts, or one more admin |
| `desktop.py` | shows the site in its own window |
| `tests/test_patterns.py` | 45 tests: `PatternTests` for the patterns alone, `AppTests` for the whole site |

## 8. The front end

**Templates.** `base.html` is the frame around every page (menu, header, alerts, search). Each page
starts with `{% extends "base.html" %}` and fills in the blocks. Pieces that are used often are
macros in `_parts.html` (icons, buttons, tables) and `_dash.html` (tiles, charts).

**JavaScript.** Each page loads only what it needs.

| Script | Page | What it does |
|---|---|---|
| `app.js` | every app page | helpers, dark mode, search (Ctrl+K), asks `/api/live` for alerts every 15 seconds |
| `request.js` | new request | asks `/api/preview` who would be alerted while you fill in the form |
| `find.js` | find donors | the blood wheel, filters and list |
| `activity.js` | requests | filters the table |
| `dash.js` | dashboards, reports | tooltips on the charts, printing |
| `track.js` | one request | the "Copy link" button |
| `location.js` | ask for blood, profile | nearest hospital, saving a hospital's location |
| `map.js` | map | hospitals and donors on a Leaflet map |
| `guide.js`, `eligibility.js` | compatibility, "Can I donate?" | the table and the questions |
| `urdu.js` | Urdu pages | translates text that other scripts add |
| `journey.js` and two helpers | landing page | the scroll position moves the 3D animation |

**CSS.** `style.css` is the shared look, `glass.css` adds the glass effect on top, and the other
files each belong to one page or a few similar ones. The landing page only uses `fonts.css` and
`story.css`.

## 9. Security

| Risk | Protection | Where |
|---|---|---|
| Stolen passwords | only a hash is stored | `register()` |
| Guessing passwords | blocked after 5 wrong tries from one place | `limits.py` |
| Forged forms (CSRF) | a secret token in every form | `csrf_protect()` |
| SQL injection | `?` in every query | `db.py` |
| Code inside names (XSS) | Jinja escapes text, JavaScript uses `textContent` | templates, `make()` in `app.js` |
| Opening someone else's request | only requests you may see are searched | `track()` |
| Using another role's pages | `@login_required("admin")` and so on | `web.py` |
| Fake hospitals | an admin must verify them | `create()`, `confirm()` |

## 10. Questions you may be asked

**Why State and not `if`?** A new status is a new class. The existing states and their rules stay
in one place each, instead of being spread over every method.

**State and Strategy look the same. What is the difference?** Both put behaviour in separate
classes. A strategy is chosen from outside (by the hospital) and stays the same. A state changes by
itself while the request moves on, and the states know about each other.

**Why are both Chain and Strategy used to find donors?** The chain decides *who* is eligible, a yes
or no for each donor. The strategy decides *the order*, and it needs the whole list for that.

**Isn't `for_role()` a Simple Factory?** That one method is: it looks up which factory to use. The
Factory Method is `create()`, which every factory writes for itself.

**Why can posting a request not be undone?** Donors have already been alerted, and a sent message
cannot be taken back. The hospital can cancel instead.

**How would you add WhatsApp alerts?** Write a `WhatsAppAdapter` with `send()` and add it to
`self.senders` in `RequestManager`. Nothing else changes.

**How would you add a check, such as a minimum age?** Save the age, write an `AgeCheck` with
`reason()`, and add it in `eligibility_chain()`.

**What are the limits?** SMS is simulated, the blood rules are simplified, and each SQL command is
saved on its own. A crash halfway through an action could therefore leave it half done. A database
transaction around the whole action would solve that.
