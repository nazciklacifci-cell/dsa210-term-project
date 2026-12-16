"""
parse_mbox.py
-------------
Reads a Gmail Takeout .mbox file of sponsorship outreach emails and builds an
anonymized table with ONE ROW PER COMPANY CONVERSATION (Gmail thread).

Only email headers (date, sender, recipient, subject) are read. Email bodies and
attachments are skipped, so a multi-GB mbox can be processed quickly.

Usage:
    python3 parse_mbox.py "path/to/file.mbox" output_folder

Outputs (in output_folder):
    emails_dataset.csv   -> anonymized, safe to put on GitHub
    PRIVATE_company_map.csv -> company_id -> real domain (NEVER upload this)
"""

import csv
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
from email.header import decode_header, make_header
from email.parser import HeaderParser
from email.utils import getaddresses, parsedate_to_datetime

ISTANBUL = timezone(timedelta(hours=3))

# Our side of the conversation: every university address.
# - MY_ADDRESS: my personal university address
# - SHARED_ACCOUNT: the club sponsorship account, which I use
# - any other @sabanciuniv.edu address: a sponsorship team member sending an
#   email I drafted (I manage the team as VP of Organization)
MY_ADDRESS = "naz.ciklacifci@sabanciuniv.edu"
SHARED_ACCOUNT = "sponsorluk.eik@sabanciuniv.edu"
CLUB_DOMAIN = "sabanciuniv.edu"


def sender_type(msg):
    """Who sent this message on our side? (names are never stored)"""
    addr = msg["from"][0][1].lower() if msg["from"] else ""
    if addr == MY_ADDRESS:
        return "naz"
    if addr == SHARED_ACCOUNT:
        return "shared_account"
    return "teammate"

# Replies that are not written by a person: we do not count them as a reply.
AUTO_REPLY_PATTERNS = re.compile(
    r"(automatic reply|auto.?reply|otomatik (yan[ıi]t|cevap)|out of (the )?office|"
    r"ofis d[ıi][şs][ıi]nda|delivery status|undeliverable|teslim edilemedi|"
    r"mail delivery|delivery has failed|iletilemedi)",
    re.IGNORECASE,
)
AUTO_SENDERS = re.compile(r"(mailer-daemon|postmaster|no-?reply|noreply)", re.IGNORECASE)

# Free email providers: the domain does not identify a company, so we use the full address.
FREE_DOMAINS = {"gmail.com", "hotmail.com", "outlook.com", "yahoo.com", "icloud.com",
                "sabanciuniv.edu", "live.com", "yandex.com"}


def decode(value):
    """Turn an encoded header like =?UTF-8?B?...?= into readable text."""
    if value is None:
        return ""
    value = str(value)
    try:
        return str(make_header(decode_header(value)))
    except Exception:
        return str(value)


# ---------------------------------------------------------------------------
# STEP 1: stream through the mbox and keep only the headers of each message
# ---------------------------------------------------------------------------
def read_headers(mbox_path):
    parser = HeaderParser()
    messages = []
    header_lines, in_header, has_attachment = [], False, False

    def finish():
        if header_lines:
            h = parser.parsestr(b"".join(header_lines).decode("utf-8", "replace"))
            messages.append({
                "thread": h.get("X-GM-THRID", ""),
                "from": getaddresses([decode(h.get("From"))]),
                "to": getaddresses([decode(h.get("To")), decode(h.get("Cc"))]),
                "date": h.get("Date"),
                "subject": decode(h.get("Subject")),
                "labels": decode(h.get("X-Gmail-Labels")),
                "has_attachment": has_attachment,
            })

    # A new message starts with a separator line like:
    # "From 1234567890@xxx Wed Sep 03 11:20:00 +0000 2026"
    separator = re.compile(rb"^From \S+ .*\d\d:\d\d:\d\d")

    with open(mbox_path, "rb") as f:
        for line in f:
            if line.startswith(b"From ") and separator.match(line):
                finish()                       # previous message is complete
                header_lines, in_header, has_attachment = [], True, False
                continue
            if in_header:
                if line in (b"\n", b"\r\n"):   # blank line = end of headers
                    in_header = False
                else:
                    header_lines.append(line)
            elif not has_attachment and line[:40].lower().startswith(b"content-disposition: attachment"):
                has_attachment = True
    finish()
    return messages


def to_datetime(raw):
    try:
        d = parsedate_to_datetime(raw)
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        return d.astimezone(ISTANBUL)
    except Exception:
        return None


def is_auto(msg, sender):
    return bool(AUTO_REPLY_PATTERNS.search(msg["subject"]) or AUTO_SENDERS.search(sender))


def company_key(addresses):
    """Identify the company by the first recipient outside the university."""
    for _, addr in addresses:
        addr = addr.lower()
        if not addr or "@" not in addr or addr.endswith("@" + CLUB_DOMAIN):
            continue
        domain = addr.split("@")[1]
        return addr if domain in FREE_DOMAINS else domain
    return None


# ---------------------------------------------------------------------------
# STEP 2: group messages into conversations and compute features
# ---------------------------------------------------------------------------
def build_rows(messages):

    threads = defaultdict(list)
    for m in messages:
        m["dt"] = to_datetime(m["date"])
        if m["dt"] is None:
            continue
        key = m["thread"] or re.sub(r"^((re|fw|fwd|ynt|ilt)\s*:\s*)+", "", m["subject"], flags=re.I).strip().lower()
        threads[key].append(m)

    rows, company_ids, skipped = [], {}, Counter()
    for msgs in threads.values():
        msgs.sort(key=lambda m: m["dt"])
        ours = lambda m: any(a.lower().endswith("@" + CLUB_DOMAIN) for _, a in m["from"])

        if not ours(msgs[0]):
            skipped["started_by_company"] += 1
            continue

        first = msgs[0]
        company = company_key(first["to"])
        if company is None:
            skipped["no_recipient"] += 1
            continue

        my_emails, reply = [first], None
        for m in msgs[1:]:
            sender = m["from"][0][1].lower() if m["from"] else ""
            if ours(m):
                if reply is None:
                    my_emails.append(m)        # a follow-up before any reply
            elif reply is None and not is_auto(m, sender):
                reply = m

        n_followups = len(my_emails) - 1
        if company not in company_ids:
            company_ids[company] = f"Company_{len(company_ids) + 1:03d}"

        row = {
            "company_id": company_ids[company],
            "first_sent": first["dt"].strftime("%Y-%m-%d %H:%M"),
            "sent_by": sender_type(first),
            "weekday": first["dt"].strftime("%A"),
            "hour": first["dt"].hour,
            "month": first["dt"].strftime("%Y-%m"),
            "subject_length": len(first["subject"]),
            "has_attachment": int(first["has_attachment"]),
            "n_followups": n_followups,
            "replied": int(reply is not None),
            "reply_after": "",
            "days_to_reply_total": "",
            "days_since_last_email": "",
        }
        if reply is not None:
            row["reply_after"] = "initial" if n_followups == 0 else f"followup_{n_followups}"
            row["days_to_reply_total"] = round((reply["dt"] - first["dt"]).total_seconds() / 86400, 1)
            row["days_since_last_email"] = round((reply["dt"] - my_emails[-1]["dt"]).total_seconds() / 86400, 1)
        rows.append(row)

    rows.sort(key=lambda r: r["first_sent"])
    print(f"Conversations kept: {len(rows)}  | skipped: {dict(skipped)}")
    return rows, company_ids


def main():
    mbox_path, out_dir = sys.argv[1], sys.argv[2]
    messages = read_headers(mbox_path)
    print(f"Messages read: {len(messages)}")
    rows, company_ids = build_rows(messages)

    with open(f"{out_dir}/emails_dataset.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    with open(f"{out_dir}/PRIVATE_company_map.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["company_id", "company"])
        for company, cid in company_ids.items():
            w.writerow([cid, company])
    print("Done.")


if __name__ == "__main__":
    main()
