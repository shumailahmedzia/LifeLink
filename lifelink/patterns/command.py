"""COMMAND pattern: every action on a request is wrapped in an object.

A button press does not change the request directly. It creates a command, such
as AcceptRequest, and hands it to the CommandHistory, which runs it. Because the
action is now an object, the app can log it and undo it later.

    app.py (client) -> CommandHistory (invoker) -> command -> RequestManager (receiver)
"""
import threading
from abc import ABC, abstractmethod
from datetime import datetime, timedelta

from .state import InvalidAction

UNDO_MINUTES = 10  # after this, people may already have acted on the news


# ---------- The commands ----------

class Command(ABC):
    """One action by one user. It keeps everything needed to run it."""
    label = ""        # how the action is described in the log
    can_undo = False

    def __init__(self, manager, user, request_id=None):
        self.manager = manager
        self.user = user
        self.request_id = request_id

    @abstractmethod
    def execute(self):
        """Does the action."""

    def undo(self):
        raise InvalidAction("This action cannot be undone")


# These three alert people. A sent message cannot be taken back, so they have
# no undo. The request can still be cancelled.

class CreateRequest(Command):
    """A hospital posts a request."""
    label = "Posted the request"

    def __init__(self, manager, user, **details):
        super().__init__(manager, user)
        self.details = details  # blood group, city, urgency, units, strategy

    def execute(self):
        request, matched = self.manager.create(self.user, **self.details)
        self.request_id = request.id  # known only after it was saved
        return matched


class AskForBlood(Command):
    """A donor asks for blood."""
    label = "Asked for blood"

    def __init__(self, manager, user, **details):
        super().__init__(manager, user)
        self.details = details  # hospital, blood group, urgency, units, patient

    def execute(self):
        request = self.manager.ask(self.user, **self.details)
        self.request_id = request.id


class ConfirmRequest(Command):
    """The hospital confirms a donor's request."""
    label = "Confirmed the request"

    def execute(self):
        self.manager.confirm(self.request_id, self.user)


class UndoableCommand(Command):
    """Remembers what the request was like before, so it can be put back."""
    can_undo = True
    change = None  # what was changed. Filled in by execute().

    def undo(self):
        self.manager.restore(self.request_id, self.change)


class AcceptRequest(UndoableCommand):
    """A donor agrees to donate."""
    label = "Accepted the request"

    def execute(self):
        self.change = self.manager.accept(self.request_id, self.user)


class FulfilRequest(UndoableCommand):
    """The donation is complete."""
    label = "Marked it as completed"

    def execute(self):
        self.change = self.manager.fulfil(self.request_id, self.user)


class CancelRequest(UndoableCommand):
    """The request is cancelled, declined or withdrawn."""
    label = "Closed the request"

    def execute(self):
        self.change = self.manager.cancel(self.request_id, self.user)


# ---------- The invoker ----------

class CommandHistory:
    """Runs commands one at a time, logs them and can undo the last one."""

    def __init__(self, db):
        self.db = db
        self.last = {}  # request id -> (its last command, when it ran)
        self.lock = threading.Lock()

    def run(self, command):
        """Runs a command. If it is refused, nothing is logged or remembered."""
        with self.lock:
            result = command.execute()
            self.last[command.request_id] = (command, datetime.now())
            self._log(command, command.label)
            return result

    def can_undo(self, user, request_id):
        """Only your own action, only the latest one, and only for a short time."""
        if request_id not in self.last:
            return False
        command, ran_at = self.last[request_id]
        in_time = datetime.now() - ran_at < timedelta(minutes=UNDO_MINUTES)
        return command.can_undo and command.user.id == user.id and in_time

    def undo(self, user, request_id):
        """Takes back the user's last action on this request."""
        with self.lock:
            if not self.can_undo(user, request_id):
                raise InvalidAction("There is nothing you can undo on this request")
            command, ran_at = self.last[request_id]
            command.undo()
            del self.last[request_id]
            self._log(command, "Undone: " + command.label)

    def _log(self, command, action):
        self.db.execute(
            "INSERT INTO action_log(request_id,user_id,action,created) VALUES(?,?,?,?)",
            (command.request_id, command.user.id, action,
             datetime.now().isoformat(timespec="minutes")))

    def log_for(self, request_id):
        """Everything that was done to a request, oldest first."""
        return self.db.query(
            "SELECT l.action, l.created, u.name FROM action_log l "
            "JOIN users u ON u.id=l.user_id WHERE l.request_id=? ORDER BY l.id",
            (request_id,))
