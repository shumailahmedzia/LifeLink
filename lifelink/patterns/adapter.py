"""ADAPTER: two services with different APIs behind one send(user, message).
The services are simulated: messages are stored, nothing is really sent."""
from abc import ABC, abstractmethod
from datetime import datetime


class SmsGateway:          # pretend third-party library
    def __init__(self, db):
        self.db = db

    def send_sms(self, number, text, user_id):
        _store(self.db, user_id, f"SMS to {number or 'no number'}", text[:160])


class MailService:         # pretend third-party library, different API
    def __init__(self, db):
        self.db = db

    def deliver(self, recipient_id, address, subject, body):
        _store(self.db, recipient_id, f"Email to {address}", f"{subject}: {body}")


def _store(db, user_id, channel, message):
    db.execute("INSERT INTO inbox(user_id,channel,message,created) VALUES(?,?,?,?)",
               (user_id, channel, message, datetime.now().isoformat(timespec="minutes")))


class NotificationSender(ABC):
    @abstractmethod
    def send(self, user, message):
        ...


class SmsAdapter(NotificationSender):
    def __init__(self, gateway):
        self.gateway = gateway

    def send(self, user, message):
        self.gateway.send_sms(user.phone, message, user.id)


class EmailAdapter(NotificationSender):
    def __init__(self, service):
        self.service = service

    def send(self, user, message):
        self.service.deliver(user.id, user.email, "LifeLink alert", message)
