"""OBSERVER: a BloodRequest tells everyone subscribed to it about changes."""


class Subject:
    def __init__(self):
        self._observers = []

    def attach(self, observer):
        if observer not in self._observers:
            self._observers.append(observer)

    def detach(self, observer):
        if observer in self._observers:
            self._observers.remove(observer)

    def detach_all(self):
        self._observers.clear()

    def notify(self, message):
        for observer in list(self._observers):
            observer.update(self, message)


class NotificationObserver:
    """Delivers a subject's messages to one user over several channels."""

    def __init__(self, user, senders):
        self.user, self.senders = user, senders

    def update(self, subject, message):
        for sender in self.senders:
            sender.send(self.user, message)
