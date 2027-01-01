"""FACTORY METHOD pattern: each factory decides which kind of User is created.

Usage: UserFactory.for_role("donor").create(name="Ali", city="Karachi")

WHO PLAYS WHICH ROLE
    Product            (what is made)     User
    Concrete products  (the real kinds)   Donor, Hospital, Admin
    Creator            (the parent)       UserFactory, with the factory method create()
    Concrete creators  (make one kind)    DonorFactory, HospitalFactory, AdminFactory
    Client             (asks for one)     RequestManager._to_user() in manager.py
"""
from abc import ABC, abstractmethod
from datetime import date


# ---------- The users ----------

class User(ABC):
    """PRODUCT. What every user has in common."""
    role = "user"

    def __init__(self, id=None, name="", email="", city="", phone="", verified=False, **_):
        # **_ ignores columns that this kind of user does not need
        self.id = id
        self.name = name
        self.email = email
        self.city = city
        self.phone = phone
        self.verified = bool(verified)

    @property
    @abstractmethod
    def dashboard(self) -> str:
        """The template of this user's home page."""


class Donor(User):
    """CONCRETE PRODUCT. Gives blood, and can also ask for it."""
    role = "donor"
    dashboard = "donor.html"

    def __init__(self, blood_group="O+", available=True, last_donation=None,
                 donations=0, **kw):
        super().__init__(**kw)
        self.blood_group = blood_group
        self.available = bool(available)
        self.donations = donations or 0
        # The database stores dates as text, so turn it into a real date
        if isinstance(last_donation, str) and last_donation:
            last_donation = date.fromisoformat(last_donation)
        self.last_donation = last_donation or None

    @property
    def badge(self):
        """The reward for the number of donations so far."""
        if self.donations >= 10:
            return "Gold Lifesaver"
        if self.donations >= 5:
            return "Silver Lifesaver"
        if self.donations >= 1:
            return "Bronze Lifesaver"
        return "New Donor"


class Hospital(User):
    """CONCRETE PRODUCT. Posts requests, after an admin has verified it."""
    role = "hospital"
    dashboard = "hospital.html"

    def __init__(self, lat=None, lng=None, **kw):
        super().__init__(**kw)
        self.lat = lat  # its exact location, or None until the hospital saves it
        self.lng = lng


class Admin(User):
    """CONCRETE PRODUCT. Verifies hospitals and sees everything."""
    role = "admin"
    dashboard = "admin.html"


# ---------- The factories ----------

class UserFactory(ABC):
    """CREATOR. The parent of the three factories below."""

    @abstractmethod
    def create(self, **data) -> User:
        """The factory method. Each factory below writes its own version."""

    @staticmethod
    def for_role(role) -> "UserFactory":
        """Picks the right factory for a role name."""
        factories = {
            "donor": DonorFactory,
            "hospital": HospitalFactory,
            "admin": AdminFactory,
        }
        if role not in factories:
            raise ValueError(f"Unknown role: {role}")
        return factories[role]()


class DonorFactory(UserFactory):
    """CONCRETE CREATOR. Makes Donor objects."""

    def create(self, **data):
        return Donor(**data)


class HospitalFactory(UserFactory):
    """CONCRETE CREATOR. Makes Hospital objects."""

    def create(self, **data):
        return Hospital(**data)


class AdminFactory(UserFactory):
    """CONCRETE CREATOR. Makes Admin objects."""

    def create(self, **data):
        data["verified"] = True  # admins never need to be verified
        return Admin(**data)
