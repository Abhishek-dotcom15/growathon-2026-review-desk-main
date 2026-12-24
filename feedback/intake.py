"""Parse one bounded CSV batch and discard source identifiers and raw text."""

import csv
import hashlib
import io
import re
from datetime import date

MAX_BYTES = 1024 * 1024
MAX_ROWS = 50
MAX_TEXT = 2000
# The whole upload is already bounded. Let parsing reach row-level validation
# even when one field exceeds the csv module's smaller default limit.
csv.field_size_limit(MAX_BYTES)
EMAIL = re.compile(r"(?<![\w.+-])[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")
PHONE = re.compile(r"(?<!\w)(?:\+?\d[\s.()-]*){8,14}\d(?!\w)")


def redact(text):
    text = EMAIL.sub("[email]", text)

    def phone_or_text(match):
        value = match.group()
        digits = sum(char.isdigit() for char in value)
        if 9 <= digits <= 15 and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            return "[phone]"
        return value

    return PHONE.sub(phone_or_text, text)


def fits_redacted_limit(text, limit):
    # Each seven-character [email] could represent a six-character address.
    # Input limits apply before masking, including when replaying saved data.
    return len(text) - text.count("[email]") <= limit


def prepare_batch(data):
    if len(data) > MAX_BYTES:
        raise ValueError("The file exceeds 1 MiB. Split it into smaller CSV files.")
    try:
        content = data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeDecodeError:
        raise ValueError("Save the CSV using UTF-8 encoding.") from None
    if "\x00" in content:
        raise ValueError("The file contains binary data. Use a UTF-8 CSV.")
    fingerprint = hashlib.sha256(data).hexdigest()
    reader = csv.reader(io.StringIO(content, newline=""), strict=True)
    rows, reviews, identities = [], [], {}
    try:
        header = [column.strip() for column in next(reader, [])]
        if "text" not in header or len(set(header)) != len(header) or "" in header:
            raise ValueError("Use unique, nonempty column headers including text.")
        for number, cells in enumerate(reader, 1):
            if number > MAX_ROWS:
                raise ValueError("Split the file into batches of 50 data rows or fewer.")
            if cells and len(cells) != len(header):
                raise ValueError(f"Row {number} has the wrong number of fields. Quote commas inside a field.")
            fields = dict(zip(header, cells))
            text = fields.get("text", "").strip()
            source = fields.get("review_id", "").strip()
            row = {"row_no": number, "bucket": "invalid", "review_id": None, "reason": None}
            rows.append(row)
            if not text or len(text) > MAX_TEXT:
                row["reason"] = "empty_text" if not text else "text_over_2000"
                continue
            if source and source in identities:
                previous, row["review_id"] = identities[source]
                same = previous == text
                row.update(bucket="duplicate" if same else "conflict",
                           reason="repeated_id_and_text" if same else "same_id_changed_text")
                continue
            display_id = f"R{len(reviews) + 1:02}"
            if source:
                identities[source] = (text, display_id)
            review_date = fields.get("date", "").strip()
            if review_date:
                try:
                    if date.fromisoformat(review_date).isoformat() != review_date:
                        raise ValueError
                except ValueError:
                    review_date = None
                    row["reason"] = "invalid_date_excluded_from_trends"
            row.update(bucket="accepted", review_id=display_id)
            identity = f"id/{source}" if source else f"row/{number}"
            source_key = hashlib.sha256(f"{fingerprint}/{identity}".encode()).hexdigest()
            content_fingerprint = hashlib.sha256(text.encode()).hexdigest()
            reviews.append({"review_id": display_id, "row_no": number, "text": redact(text),
                            "date": review_date or None, "source_key": source_key,
                            "content_fingerprint": content_fingerprint})
    except csv.Error:
        raise ValueError("Malformed CSV. Check quoting, delimiters and field sizes.") from None
    return {"fingerprint": fingerprint, "rows": rows, "reviews": reviews}
