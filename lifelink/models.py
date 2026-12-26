"""The blood request: the main object that moves through the app."""
from .constants import STATE_LABELS
from .patterns.state import STATES, Open


class BloodRequest:
    """One request for blood.

    It uses the State pattern: confirm, accept, fulfil and cancel are passed to
    the current state object, which decides whether they are allowed.
    """

    def __init__(self, id, hospital_id, blood_group, city, urgency, units,
                 state="Open", donor_id=None, created="", requester_id=None,
                 patient=""):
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
        self.restore(state, donor_id)

    @property
    def state(self):
        """The name of the current state, such as "Open"."""
        return self._state.name

    def set_state(self, state):
        """Moves to a new state. Only the state objects call this."""
        self._state = state

    def restore(self, state_name, donor_id):
        """Sets the state from its saved name: after loading, or for an undo."""
        state_class = STATES.get(state_name, Open)
        self._state = state_class()
        self.donor_id = donor_id  # empty until a donor accepts

    def status_message(self):
        """The message people get when the request changes."""
        return (f"Request #{self.id} ({self.blood_group}, {self.city}) "
                f"is now: {STATE_LABELS[self.state]}")

    # Each action is handled by the current state object

    def confirm(self):
        self._state.confirm(self)

    def accept(self, donor_id):
        self._state.accept(self, donor_id)

    def fulfil(self):
        self._state.fulfil(self)

    def cancel(self):
        self._state.cancel(self)
