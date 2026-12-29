"""ADAPTER pattern: makes two different services look the same.

The SMS and email services have different methods. Each adapter wraps one of
them, so the rest of the app only needs to know send(user, message, request_id).
SMS is simulated: the message is stored, but nothing is really sent. Emails are sent
when the site has the settings for it (see mail.py).
"""
from abc import ABC, abstractmethod
from datetime import datetime


def _store(db, user_id, channel, message, request_id):
    """Saves a message in the inbox table, where the Alerts panel reads it.
    The request id lets a click on the alert open the right request."""
    now = datetime.now().isoformat(timespec="minutes")
    db.execute("INSERT INTO inbox(user_id,channel,message,created,request_id) "
               "VALUES(?,?,?,?,?)", (user_id, channel, message, now, request_id))


# ---------- The two services (imagine they came from other companies) ----------

class SmsGateway:
    def __init__(self, db):
        self.db = db

    def send_sms(self, number, text, user_id, request_id):
        channel = f"SMS to {number or 'no number'}"
        text = text[:160]  # an SMS holds 160 characters
        _store(self.db, user_id, channel, text, request_id)


class MailService:
    def __init__(self, db, outbox):
        self.db = db
        self.outbox = outbox

    def deliver(self, recipient_id, address, subject, body, request_id):
        _store(self.db, recipient_id, f"Email to {address}", f"{subject}: {body}",
               request_id)
        self.outbox.add(address, subject, body,
                        f"/request/{request_id}" if request_id else "/dashboard")


# ---------- The adapters ----------

class NotificationSender(ABC):
    """What the rest of the app expects from every channel."""

    @abstractmethod
    def send(self, user, message, request_id=None):
        ...


class SmsAdapter(NotificationSender):
    """Turns send() into send_sms()."""

    def __init__(self, gateway):
        self.gateway = gateway

    def send(self, user, message, request_id=None):
        self.gateway.send_sms(user.phone, message, user.id, request_id)


class EmailAdapter(NotificationSender):
    """Turns send() into deliver()."""

    def __init__(self, service):
        self.service = service

    def send(self, user, message, request_id=None):
        self.service.deliver(user.id, user.email, "LifeLink alert", message, request_id)
