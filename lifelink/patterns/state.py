"""STATE pattern: what you can do with a request depends on its current state.

    Pending ---> Open ---> Matched ---> Fulfilled
       |           |          |
    Declined   Cancelled   Cancelled

A hospital's own request starts at Open. A donor's request starts at Pending.
"""


class InvalidAction(Exception):
    """Something that is not allowed. Its message is shown to the user."""


class RequestState:
    """The parent of every state. Nothing is allowed unless a state says so."""
    name = ""

    def confirm(self, request):
        raise InvalidAction("This request does not need confirming")

    def accept(self, request, donor_id):
        raise InvalidAction(f"Cannot accept a {self.name} request")

    def fulfil(self, request):
        raise InvalidAction(f"Cannot fulfil a {self.name} request")

    def cancel(self, request):
        raise InvalidAction(f"Cannot cancel a {self.name} request")


class Pending(RequestState):
    """A donor asked for blood. No donor is alerted until the hospital confirms."""
    name = "Pending"

    def confirm(self, request):
        request.set_state(Open())

    def cancel(self, request):
        request.set_state(Declined())


class Open(RequestState):
    """Donors were alerted and we are waiting for one to accept."""
    name = "Open"

    def accept(self, request, donor_id):
        request.donor_id = donor_id
        request.set_state(Matched())

    def cancel(self, request):
        request.set_state(Cancelled())


class Matched(RequestState):
    """A donor accepted. The donation has not happened yet."""
    name = "Matched"

    def fulfil(self, request):
        request.set_state(Fulfilled())

    def cancel(self, request):
        request.set_state(Cancelled())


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
