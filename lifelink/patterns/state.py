"""STATE pattern: what you can do with a request depends on its current state.

    Pending ---> Open ---> Matched ---> Fulfilled
       |           |          |
    Declined   Cancelled   Cancelled

A hospital's own request starts at Open. A donor's request starts at Pending.
It stays Open until every unit has a donor, and is Fulfilled when all have donated.
When a donor drops out, a Matched request goes back to Open.

WHO PLAYS WHICH ROLE
    Context          (has a state)        BloodRequest in models.py
    State            (the common parent)  RequestState
    Concrete states  (one per status)     Pending, Open, Matched, Fulfilled, Cancelled, Declined

In every method below, "request" is the Context. A state changes it with request.set_state().
"""


class InvalidAction(Exception):
    """Something that is not allowed. Its message is shown to the user."""


class RequestState:
    """STATE. The parent of every state. Nothing is allowed unless a state says so."""
    name = ""  # the text that is saved in the database

    def confirm(self, request):
        raise InvalidAction("This request does not need confirming")

    def accept(self, request, donor_id):
        raise InvalidAction(f"Cannot accept a {self.name} request")

    def fulfil(self, request, donor_id):
        raise InvalidAction(f"Cannot fulfil a {self.name} request")

    def drop(self, request, donor_id):
        raise InvalidAction(f"Cannot change the donors of a {self.name} request")

    def cancel(self, request):
        raise InvalidAction(f"Cannot cancel a {self.name} request")


class Pending(RequestState):
    """A donor asked for blood. No donor is alerted until the hospital confirms."""
    name = "Pending"

    def confirm(self, request):
        request.set_state(Open())      # Pending -> Open

    def cancel(self, request):
        request.set_state(Declined())  # Pending -> Declined


class Active(RequestState):
    """What Open and Matched have in common: donors may give, drop out or be let go."""

    @staticmethod
    def _take(request, donor_id):
        """Takes a donor off the waiting list."""
        if donor_id not in request.waiting:
            raise InvalidAction("This donor is not waiting to donate")
        request.waiting.remove(donor_id)

    def fulfil(self, request, donor_id):
        self._take(request, donor_id)
        request.donated.append(donor_id)
        if len(request.donated) >= request.units:
            request.set_state(Fulfilled())  # the last unit was given

    def drop(self, request, donor_id):
        self._take(request, donor_id)
        request.set_state(Open())  # Matched -> Open: this unit needs a new donor

    def cancel(self, request):
        request.set_state(Cancelled())


class Open(Active):
    """Donors were alerted, and some units still need a donor."""
    name = "Open"

    def accept(self, request, donor_id):
        if donor_id in request.waiting + request.donated:
            raise InvalidAction("You already accepted this request")
        request.waiting.append(donor_id)
        if request.found >= request.units:
            request.set_state(Matched())  # Open -> Matched: every unit has a donor


class Matched(Active):
    """Every unit has a donor. Not all of them have donated yet.
    It has no accept(), so one donor too many is refused by RequestState."""
    name = "Matched"


# The last three are final. They add no methods, so every action is refused.

class Fulfilled(RequestState):
    """The donation is complete."""
    name = "Fulfilled"


class Cancelled(RequestState):
    """Closed after donors were alerted."""
    name = "Cancelled"


class Declined(RequestState):
    """Closed before the hospital confirmed it."""
    name = "Declined"


# Finds a state class by the name saved in the database
STATES = {
    "Pending": Pending,
    "Open": Open,
    "Matched": Matched,
    "Fulfilled": Fulfilled,
    "Cancelled": Cancelled,
    "Declined": Declined,
}
