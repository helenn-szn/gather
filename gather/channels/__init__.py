"""Messaging channels. Each one turns its service into the same shape:

    IncomingMessage(channel, sender_id, sender_name, text, reply_ref)

so Uncle's logic doesn't care whether a guest wrote by email or Telegram.
Adding WhatsApp later means adding one more module here.
"""
from dataclasses import dataclass, field


@dataclass
class IncomingMessage:
    channel: str        # "email" or "telegram"
    sender_id: str      # email address or Telegram chat id
    sender_name: str
    text: str
    reply_ref: str      # what the channel needs to reply in-thread
    attachments: list = field(default_factory=list)  # email attachments (for photos)
    thread_id: str = ""     # email thread, used to find the event when a guest has several
    subject: str = ""
