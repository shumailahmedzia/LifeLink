"""The blood request: the main object that moves through the app."""
from .constants import STATE_LABELS
from .patterns.state import STATES, Open


class BloodRequest:
    """One request for blood.

    This is the CONTEXT of the State pattern (see patterns/state.py): confirm, accept, fulfil, drop and cancel are passed to
    the current state object, which decides whether they are allowed.
    """

    def __init__(self, id, hospital_id, blood_group, city, urgency, units,
                 state="Open", created="", requester_id=None, patient="", version=0,
                 waiting=(), donated=(), **_):
        # **_ ignores columns that are no longer used
        self.id = id
        self.hospital_id = hospital_id
        self.blood_group = blood_group
        self.city = city
        self.urgency = urgency
        self.units = units
        self.created = created
        # These two are set only when a donor asked for this blood,
        # for themselves or for a relative
        self.requester_id = requester_id
        self.patient = patient
        self.version = version          # goes up with every change
        self.waiting = list(waiting)    # ids of donors who accepted
        self.donated = list(donated)    # ids of donors who gave their unit
        self.restore(state)

    @property
    def found(self):
        """Units that have a donor. Every donor gives one unit."""
        return len(self.waiting) + len(self.donated)

    @property
    def state(self):
        """The name of the current state, such as "Open"."""
        return self._state.name

    def set_state(self, state):
        """Moves to a new state. Only the state objects call this."""
        self._state = state

    def restore(self, state_name):
        """Sets the state from its saved name: after loading, or for an undo."""
        state_class = STATES.get(state_name, Open)  # "Matched" -> the class Matched
        self._state = state_class()

    def status_message(self):
        """The message people get when the request changes."""
        name = f"Request #{self.id} ({self.blood_group}, {self.city})"
        if self.state == "Open" and self.found:
            return f"{name}: {self.found} of {self.units} units have a donor"
        if self.state == "Matched" and self.donated:
            return f"{name}: {len(self.donated)} of {self.units} units donated"
        return f"{name} is now: {STATE_LABELS[self.state]}"

    # ---------- Actions: each one is handled by the current state object ----------
    # There is no "if state == ..." here. That is the point of the State pattern.

    def confirm(self):
        self._state.confirm(self)

    def accept(self, donor_id):
        self._state.accept(self, donor_id)

    def fulfil(self, donor_id):
        self._state.fulfil(self, donor_id)

    def drop(self, donor_id):
        self._state.drop(self, donor_id)

    def cancel(self):
        self._state.cancel(self)
