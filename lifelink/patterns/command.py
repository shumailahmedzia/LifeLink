"""COMMAND pattern: every action on a request is wrapped in an object.

A button press does not change the request directly. It creates a command, such
as AcceptRequest, and hands it to the CommandHistory, which runs it. Because the
action is now an object, the app can log it and undo it later.

    web.py (client) -> CommandHistory (invoker) -> command -> RequestManager (receiver)

WHO PLAYS WHICH ROLE
    Client             (makes the command)   the routes in web.py
    Invoker            (runs and logs it)    CommandHistory
    Command            (the common parent)   Command, UndoableCommand
    Concrete commands  (one per button)      CreateRequest, AcceptRequest, ...
    Receiver           (does the real work)  RequestManager in manager.py
"""
import json
import threading
from abc import ABC, abstractmethod
from datetime import datetime, timedelta

from .state import InvalidAction

UNDO_MINUTES = 10  # after this, people may already have acted on the news


# ---------- The commands ----------

class Command(ABC):
    """COMMAND. One action by one user. It keeps everything needed to run it."""
    label = ""        # how the action is described in the log
    can_undo = False  # UndoableCommand below changes this to True

    def __init__(self, manager, user, request_id=None):
        self.manager = manager
        self.user = user
        self.request_id = request_id

    @abstractmethod
    def execute(self):
        """Does the action."""

    def undo(self):
        """Takes the action back. Refused, unless a command writes its own version."""
        raise InvalidAction("This action cannot be undone")


# ----- Without undo -----
# These five alert people, and a sent message cannot be taken back.
# The request can still be cancelled.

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


class DropDonor(Command):
    """A donor who accepted cannot come. There is no undo, but they can accept again."""
    label = "Took a donor off the request"

    def __init__(self, manager, user, request_id=None, donor_id=None):
        super().__init__(manager, user, request_id)
        self.donor_id = donor_id

    def execute(self):
        self.manager.drop(self.request_id, self.user, self.donor_id)


class PickTime(Command):
    """A donor says when they will come. Picking again replaces the time."""
    label = "Picked a time"

    def __init__(self, manager, user, request_id=None, slot=""):
        super().__init__(manager, user, request_id)
        self.slot = slot

    def execute(self):
        self.manager.pick_time(self.request_id, self.user, self.slot)


# ----- With undo -----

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
    """One donor has donated."""
    label = "Marked it as completed"

    def __init__(self, manager, user, request_id=None, donor_id=None):
        super().__init__(manager, user, request_id)
        self.donor_id = donor_id

    def execute(self):
        self.change = self.manager.fulfil(self.request_id, self.user, self.donor_id)


class CancelRequest(UndoableCommand):
    """The request is cancelled, declined or withdrawn."""
    label = "Closed the request"

    def execute(self):
        self.change = self.manager.cancel(self.request_id, self.user)


# The log stores the label, and an undo uses it to find the command again
UNDOABLE = {
    AcceptRequest.label: AcceptRequest,
    FulfilRequest.label: FulfilRequest,
    CancelRequest.label: CancelRequest,
}


# ---------- The invoker ----------

class CommandHistory:
    """INVOKER. Runs commands one at a time, logs them and can undo the last one.
    It never needs to know what a command does, only that it has execute() and undo()."""

    def __init__(self, db, manager):
        self.db = db
        self.manager = manager
        self.lock = threading.Lock()

    def run(self, command):
        """Runs a command. If it is refused, nothing is logged."""
        with self.lock:
            # 1. Do it. An InvalidAction error stops here, before anything is logged
            result = command.execute()
            # 2. Keep what an undo needs, as text, because the log is a database table
            change = json.dumps(command.change) if command.can_undo else None
            # 3. Write it in the log
            self._log(command, command.label, change)
            return result

    def can_undo(self, user, request_id):
        """Only your own action, only the latest one, and only for a short time."""
        return self._last_command(user, request_id) is not None

    def _last_command(self, user, request_id):
        """The command that this user may undo now, built again from the log."""
        row = self.db.one("SELECT * FROM action_log WHERE request_id=? ORDER BY id DESC LIMIT 1",
                          (request_id,))
        if not row or not row["change"] or row["user_id"] != user.id:
            return None  # nothing logged, no undo for it, or someone else did it
        ran_at = datetime.fromisoformat(row["created"])
        if datetime.now() - ran_at >= timedelta(minutes=UNDO_MINUTES):
            return None  # too long ago
        # Make the same kind of command again, and give it back what it had changed
        command = UNDOABLE[row["action"]](self.manager, user, request_id)
        command.change = json.loads(row["change"])
        if "version" not in command.change:
            return None  # logged before a request could have several donors
        return command

    def undo(self, user, request_id):
        """Takes back the user's last action on this request."""
        with self.lock:
            command = self._last_command(user, request_id)
            if not command:
                raise InvalidAction("There is nothing you can undo on this request")
            command.undo()
            self._log(command, "Undone: " + command.label)

    def _log(self, command, action, change=None):
        """change is what an undo needs to know. It is empty when there is no undo."""
        self.db.execute(
            "INSERT INTO action_log(request_id,user_id,action,created,change) VALUES(?,?,?,?,?)",
            (command.request_id, command.user.id, action,
             datetime.now().isoformat(timespec="seconds"), change))

    def log_for(self, request_id):
        """Everything that was done to a request, oldest first."""
        return self.db.query(
            "SELECT l.action, l.created, u.name FROM action_log l "
            "JOIN users u ON u.id=l.user_id WHERE l.request_id=? ORDER BY l.id",
            (request_id,))
