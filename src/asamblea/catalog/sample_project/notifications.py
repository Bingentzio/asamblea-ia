"""Sends reminders to the members of a (made-up) neighbourhood library."""

import smtplib
import time

MAX_RETRIES = 5


def send_reminder(member, book):
    message = f"Hola {member['name']}, el libro {book['title']} vence mañana."
    for attempt in range(MAX_RETRIES):
        try:
            with smtplib.SMTP("localhost") as server:
                server.sendmail("biblioteca@example.org", member["email"], message)
            return True
        except Exception:
            time.sleep(2 ** attempt)
    return False


def send_all(members, loans):
    sent = 0
    for loan in loans:
        member = members[loan["member_id"]]
        if send_reminder(member, loan["book"]):
            sent += 1
    return sent
