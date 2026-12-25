"""FACTORY METHOD: each factory decides which kind of User gets created."""
from abc import ABC, abstractmethod
from datetime import date


class User(ABC):
    role = "user"

    def __init__(self, id=None, name="", email="", city="", phone="", verified=False, **_):
        self.id, self.name, self.email = id, name, email
        self.city, self.phone, self.verified = city, phone, bool(verified)

    @property
    @abstractmethod
    def dashboard(self) -> str:
        """Template shown after login."""


class Donor(User):
    role = "donor"
    dashboard = "donor.html"

    def __init__(self, blood_group="O+", available=True, last_donation=None,
                 donations=0, **kw):
        super().__init__(**kw)
        self.blood_group, self.available = blood_group, bool(available)
        self.donations = donations or 0
        self.last_donation = (date.fromisoformat(last_donation)
                              if isinstance(last_donation, str) and last_donation
                              else last_donation or None)
        self.inbox = []

    def update(self, request, message):
        """Observer interface."""
        self.inbox.append(message)

    @property
    def badge(self):
        if self.donations >= 10:
            return "Gold Lifesaver"
        if self.donations >= 5:
            return "Silver Lifesaver"
        if self.donations >= 1:
            return "Bronze Lifesaver"
        return "New Donor"


class Hospital(User):
    role = "hospital"
    dashboard = "hospital.html"


class Admin(User):
    role = "admin"
    dashboard = "admin.html"


class UserFactory(ABC):
    @abstractmethod
    def create(self, **data) -> User:
        ...

    @staticmethod
    def for_role(role) -> "UserFactory":
        factories = {"donor": DonorFactory, "hospital": HospitalFactory,
                     "admin": AdminFactory}
        if role not in factories:
            raise ValueError(f"Unknown role: {role}")
        return factories[role]()


class DonorFactory(UserFactory):
    def create(self, **data):
        return Donor(**data)


class HospitalFactory(UserFactory):
    def create(self, **data):
        return Hospital(**data)


class AdminFactory(UserFactory):
    def create(self, **data):
        data["verified"] = True
        return Admin(**data)
