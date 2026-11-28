"""Read a guest list from a file the host uploads: CSV, Excel (.xlsx), Word (.docx)
or plain text. Finds every email address and the name that goes with it.

Handles:  "Ada Obi, ada@x.com" lines,  "Ada Obi <ada@x.com>",  spreadsheets with or
without a header row (Name / Email, First name / Last name / E-mail 1 - Value from a
Google or Outlook contacts export),  Word tables,  and bare lists of emails (the name
is then made from the address: ada.obi@x.com -> Ada Obi).

Nothing here is saved: it returns what it found so the host can check it first.
Uses only the standard library; zip-based files are size-checked before reading.
"""
import csv
import io
import re
import zipfile
from xml.etree import ElementTree as ET

from .events import EMAIL_RE

MAX_FILE = 3 * 1024 * 1024        # 3 MB upload
MAX_UNZIPPED = 25 * 1024 * 1024   # refuse "zip bombs"
MAX_GUESTS = 1000
EMAIL_FIND = re.compile(r"[A-Za-z0-9._%+\-']+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
NAMEISH = re.compile(r"^[^\d@:/\\]{1,60}$")


class ImportError_(ValueError):
    pass


# ---------- turning a file into rows of cells ----------
def _text(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-16"):
        try:
            t = data.decode(enc)
            if enc == "utf-16" and not data[:2] in (b"\xff\xfe", b"\xfe\xff"):
                continue
            return t
        except UnicodeDecodeError:
            pass
    return data.decode("latin-1")


def _csv_rows(text: str) -> list[list[str]]:
    sample = text[:4000]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    return [r for r in csv.reader(io.StringIO(text), dialect)]


def _zip(data: bytes) -> zipfile.ZipFile:
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise ImportError_("That file looks damaged. Try saving it again, or as CSV.")
    if sum(i.file_size for i in z.infolist()) > MAX_UNZIPPED:
        raise ImportError_("That file is too big to read.")
    return z


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _xlsx_rows(data: bytes) -> list[list[str]]:
    z = _zip(data)
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")):
            shared.append("".join(t.text or "" for t in si.iter() if _local(t.tag) == "t"))
    sheets = sorted(n for n in z.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n))
    if not sheets:
        raise ImportError_("No sheet found in that Excel file.")
    rows = []
    for row in ET.fromstring(z.read(sheets[0])).iter():
        if _local(row.tag) != "row":
            continue
        cells = {}
        for c in row:
            if _local(c.tag) != "c":
                continue
            ref = re.match(r"[A-Z]+", c.get("r", "")) or None
            col = 0
            for ch in (ref.group(0) if ref else ""):
                col = col * 26 + ord(ch) - 64
            col = col - 1 if col else len(cells)
            kind, val = c.get("t"), ""
            if kind == "s":
                v = next((x for x in c if _local(x.tag) == "v"), None)
                val = shared[int(v.text)] if v is not None and v.text and v.text.isdigit() and int(v.text) < len(shared) else ""
            elif kind == "inlineStr":
                val = "".join(t.text or "" for t in c.iter() if _local(t.tag) == "t")
            else:
                v = next((x for x in c if _local(x.tag) == "v"), None)
                val = v.text if v is not None and v.text else ""
            cells[col] = val
        if cells:
            rows.append([cells.get(i, "") for i in range(max(cells) + 1)])
    return rows


def _docx_rows(data: bytes) -> list[list[str]]:
    z = _zip(data)
    if "word/document.xml" not in z.namelist():
        raise ImportError_("That doesn't look like a Word document.")
    root = ET.fromstring(z.read("word/document.xml"))
    rows = []

    def text_of(el):
        out = []
        for x in el.iter():
            t = _local(x.tag)
            if t == "t":
                out.append(x.text or "")
            elif t in ("br", "tab"):
                out.append(" ")
        return "".join(out).strip()

    def walk(el):
        for child in el:
            t = _local(child.tag)
            if t == "tbl":
                for tr in child.iter():
                    if _local(tr.tag) == "tr":
                        rows.append([text_of(tc) for tc in tr if _local(tc.tag) == "tc"])
            elif t == "p":
                rows.append([text_of(child)])
            else:
                walk(child)
    walk(root)
    return rows


def rows_from_file(filename: str, data: bytes) -> list[list[str]]:
    if len(data) > MAX_FILE:
        raise ImportError_("That file is over 3 MB. Split it, or save just the names and emails as CSV.")
    ext = (filename or "").lower().rsplit(".", 1)[-1] if "." in (filename or "") else ""
    if ext in ("xls", "doc", "pdf", "numbers", "pages", "vcf"):
        raise ImportError_(f"Gus can't read .{ext} files. Save it as .xlsx, .csv or .docx and try again.")
    if data[:2] == b"PK":  # .xlsx and .docx are zip files inside
        names = _zip(data).namelist()
        if any(n.startswith("xl/") for n in names):
            return _xlsx_rows(data)
        if any(n.startswith("word/") for n in names):
            return _docx_rows(data)
        raise ImportError_("Gus can't read that file. Save it as .xlsx, .csv or .docx and try again.")
    text = _text(data)
    if ext in ("csv", "tsv") or (ext != "txt" and re.search(r"[,;\t]", text[:2000]) and "\n" in text.strip()):
        return _csv_rows(text)
    return [[line] for line in text.splitlines()]


# ---------- finding guests in the rows ----------
def name_from_email(email: str) -> str:
    local = email.split("@", 1)[0]
    parts = [p for p in re.split(r"[._\-+]+", re.sub(r"\d+", " ", local)) if p.strip()]
    return " ".join(p.strip().capitalize() for p in parts)[:60] or local[:60]


def _clean_name(s: str) -> str:
    s = re.sub(r"(?i)\b(e-?mail|name)\s*[:=-]", " ", s)
    s = re.sub(r"[<>()\[\]{}\"“”|,;:]+", " ", s)
    s = re.sub(r"^\s*(\d+[.)]|[-*•–])\s*", "", s)  # list numbering / bullets
    s = " ".join(s.split()).strip(" -–.'")
    return s[:60] if NAMEISH.match(s or "x@") else ""


def _header(rows: list[list[str]]):
    """If one of the first rows is a header (has an 'email' column), map its columns."""
    for i, row in enumerate(rows[:5]):
        low = [c.strip().lower() for c in row]
        if any("@" in c for c in low):
            return None
        mail = [j for j, c in enumerate(low) if "mail" in c and "type" not in c]
        if not mail:
            continue
        full = [j for j, c in enumerate(low) if c in ("name", "full name", "fullname", "guest", "guest name", "display name", "names")]
        first = [j for j, c in enumerate(low) if "first" in c and "name" in c or c in ("given name", "first")]
        last = [j for j, c in enumerate(low) if ("last" in c or "sur" in c or "family" in c) and "name" in c or c in ("surname", "last")]
        return {"row": i, "mail": mail, "full": full[:1], "first": first[:1], "last": last[:1]}
    return None


def guests_from_rows(rows: list[list[str]]) -> tuple[list[dict], int]:
    """Returns ([{name, email}], number of lines that had no usable email)."""
    found: dict[str, str] = {}
    skipped = 0
    head = _header(rows)
    start = head["row"] + 1 if head else 0

    def add(email: str, name: str):
        email = email.strip().strip(".").lower()
        if not EMAIL_RE.match(email) or email in found or len(found) >= MAX_GUESTS:
            return
        found[email] = (name or name_from_email(email))[:60]

    for row in rows[start:]:
        cells = [str(c or "").strip() for c in row]
        if not any(cells):
            continue
        joined = " ".join(cells)
        emails = EMAIL_FIND.findall(joined)
        if not emails:
            skipped += 1
            continue
        if head:
            mailcol = next((cells[j] for j in head["mail"] if j < len(cells) and "@" in cells[j]), "")
            email = (EMAIL_FIND.findall(mailcol) or emails)[0]
            pick = lambda js: " ".join(cells[j] for j in js if j < len(cells) and cells[j])
            name = pick(head["full"]) or " ".join(filter(None, [pick(head["first"]), pick(head["last"])]))
            add(email, _clean_name(name))
            continue
        if len([c for c in cells if c]) > 1:  # spreadsheet row without a header
            email = emails[0]
            names = [_clean_name(c) for c in cells if c and "@" not in c]
            names = [n for n in names if n]
            add(email, " ".join(names[:2]) if len(names) == 2 and len(names[0].split()) == 1 and len(names[1].split()) == 1 else (names[0] if names else ""))
            continue
        line = cells[0] if cells[0] else joined
        # one line can hold several people: "Ada <a@x.com>, Kofi <k@x.com>"
        pieces = re.split(r"[;,\n](?=[^@]*@)", line) if len(emails) > 1 else [line]
        for piece in pieces:
            em = EMAIL_FIND.findall(piece)
            if not em:
                continue
            for e in em[1:]:
                add(e, "")
            add(em[0], _clean_name(piece.replace(em[0], " ")))
    return [{"name": n, "email": e} for e, n in found.items()], skipped


def read(filename: str, data: bytes) -> dict:
    rows = rows_from_file(filename, data)
    guests, skipped = guests_from_rows(rows)
    if not guests:
        raise ImportError_("Gus couldn't find any email addresses in that file.")
    return {"guests": guests, "skipped": skipped, "more": len(guests) >= MAX_GUESTS}
