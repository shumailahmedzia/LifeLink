"""Sends real emails, when the settings for it exist (see README).

Without LIFELINK_MAIL_USER and LIFELINK_MAIL_PASSWORD nothing is sent, and alerts
are only shown inside LifeLink.
"""
import logging
import os
import smtplib
import ssl
import threading
from email.message import EmailMessage

FOOTER = ("You get this email because this address has a LifeLink account. "
          "Donors can turn alerts off on their profile.")


class Outbox:
    """Collects the emails of one page load. They are sent together at its end, over
    one connection, so nobody else has to wait while the database is locked."""

    def __init__(self):
        self.local = threading.local()  # every page load runs in its own thread

    @property
    def ready(self):
        """True when this site can send emails."""
        return bool(os.environ.get("LIFELINK_MAIL_USER")
                    and os.environ.get("LIFELINK_MAIL_PASSWORD"))

    @property
    def waiting(self):
        if not hasattr(self.local, "emails"):
            self.local.emails = []
        return self.local.emails

    def add(self, address, subject, text, path="/"):
        """path is the page of LifeLink that the email links to."""
        if self.ready:
            self.waiting.append((address, subject, text, path))

    def clear(self):
        self.waiting.clear()

    def send_all(self, site):
        """Sends what is waiting. A problem is logged, but never breaks the page."""
        emails, self.local.emails = self.waiting, []
        if not emails:
            return
        try:
            with self._connect() as server:
                for email in emails:
                    try:
                        server.send_message(self._build(site, *email))
                    except (smtplib.SMTPRecipientsRefused, smtplib.SMTPDataError, ValueError) as error:
                        # One wrong address must not stop the others
                        logging.warning("An email was refused: %s", type(error).__name__)
        except (OSError, smtplib.SMTPException) as error:
            logging.error("Emails could not be sent: %s", type(error).__name__)

    @staticmethod
    def _connect():
        """Logs in to the mail server. Always encrypted."""
        server = smtplib.SMTP(os.environ.get("LIFELINK_MAIL_HOST", "smtp.gmail.com"),
                              int(os.environ.get("LIFELINK_MAIL_PORT", "587")), timeout=10)
        try:
            server.starttls(context=ssl.create_default_context())
            server.login(os.environ["LIFELINK_MAIL_USER"], os.environ["LIFELINK_MAIL_PASSWORD"])
        except Exception:
            server.close()
            raise
        return server

    @staticmethod
    def _build(site, address, subject, text, path):
        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = f"LifeLink <{os.environ['LIFELINK_MAIL_USER']}>"
        message["To"] = address
        message.set_content(f"{text}\n\n{site}{path}\n\n--\n{FOOTER}\n")
        return message
