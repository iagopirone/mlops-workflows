"""Name what the transport must do with a message after handling it."""

from enum import StrEnum


class Outcome(StrEnum):
    """Tell the transport how to settle a message.

    - ``ACK``: done (or already handled by another delivery); remove it.
    - ``RETRY``: a temporary failure before the execution started; return
      the message to the queue, up to the queue's delivery limit.
    - ``DEAD_LETTER``: retrying would not help; move it to the dead-letter
      queue for inspection.
    """

    ACK = "ack"
    RETRY = "retry"
    DEAD_LETTER = "dead_letter"
