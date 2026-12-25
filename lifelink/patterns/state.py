"""STATE: what a request is allowed to do depends on its current state."""


class InvalidAction(Exception):
    pass


class RequestState:
    name = ""

    def accept(self, request, donor_id):
        raise InvalidAction(f"Cannot accept a {self.name} request")

    def fulfil(self, request):
        raise InvalidAction(f"Cannot fulfil a {self.name} request")

    def cancel(self, request):
        raise InvalidAction(f"Cannot cancel a {self.name} request")


class Open(RequestState):
    name = "Open"

    def accept(self, request, donor_id):
        request.donor_id = donor_id
        request.set_state(Matched())

    def cancel(self, request):
        request.set_state(Cancelled())


class Matched(RequestState):
    name = "Matched"

    def fulfil(self, request):
        request.set_state(Fulfilled())

    def cancel(self, request):
        request.set_state(Cancelled())


class Fulfilled(RequestState):
    name = "Fulfilled"


class Cancelled(RequestState):
    name = "Cancelled"


STATES = {s.name: s for s in (Open, Matched, Fulfilled, Cancelled)}
