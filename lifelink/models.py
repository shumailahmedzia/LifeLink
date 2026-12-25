from .patterns.observer import Subject
from .patterns.state import STATES, Open


class BloodRequest(Subject):
    def __init__(self, id, hospital_id, blood_group, city, urgency, units,
                 state="Open", donor_id=None, created=""):
        super().__init__()
        self.id, self.hospital_id, self.blood_group = id, hospital_id, blood_group
        self.city, self.urgency, self.units = city, urgency, units
        self.donor_id, self.created = donor_id, created
        self._state = STATES.get(state, Open)()

    @property
    def state(self):
        return self._state.name

    def set_state(self, state):
        self._state = state
        self.notify(f"Request #{self.id} ({self.blood_group}, {self.city}) "
                    f"is now {state.name}")

    def accept(self, donor_id):
        self._state.accept(self, donor_id)

    def fulfil(self):
        self._state.fulfil(self)

    def cancel(self):
        self._state.cancel(self)
