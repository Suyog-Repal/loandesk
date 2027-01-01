"""Reads text PDFs into words with positions, and finds quotes, dates and amounts in that text."""

import re
import threading
import unicodedata
from datetime import date
from decimal import Decimal
from typing import NamedTuple

import pymupdf

from app.underwriting.models import Model

MAX_BYTES, MAX_PAGES = 5 * 1024 * 1024, 20
MAX_UNPACKED = 2 * 1024 * 1024  # page content after decompression. A full statement page needs about 50 KB
MAX_UNPACKED_FILE = 32 * 1024 * 1024  # everything but images, fonts included
MAX_PIXELS = 16_000_000  # one image. A page scanned at 400 dots per inch has 15 million
_MUPDF = threading.Lock()  # MuPDF is not thread safe, and uploads are checked while a run may be reading
pymupdf.TOOLS.mupdf_display_errors(False)
pymupdf.TOOLS.mupdf_display_warnings(False)


class DocumentError(Exception):
    """The file cannot be used. The message is safe to show and holds no document text."""


class Evidence(Model):
    document: str
    page: int  # from 1
    quote: str
    box: tuple[float, float, float, float]  # x0, y0, x1, y1 in PDF points


class Word(NamedTuple):
    text: str
    box: tuple[float, float, float, float]
    line: int


def clean(text: str) -> str:
    """One form for look-alike characters, without invisible ones, so that quotes compare fairly."""
    text = re.sub("[\u2010-\u2015\u2212]", "-", unicodedata.normalize("NFKC", text.replace("\0", "")))
    return " ".join("".join(c for c in text if unicodedata.category(c) != "Cf").split())


class Page:
    def __init__(self, document: str, number: int, raw_words: list[tuple]):
        self.document, self.number = document, number
        rows: list[list[tuple]] = []
        for w in sorted(raw_words, key=lambda w: w[1] + w[3]):
            first = rows[-1][0] if rows else None
            # Words share a line when their centres are close. Font sizes differ within a table row.
            if first and (w[1] + w[3] - first[1] - first[3]) / 2 <= 0.4 * (first[3] - first[1]):
                rows[-1].append(w)
            else:
                rows.append([w])
        self.words = [
            Word(part, tuple(w[:4]), n)
            for n, row in enumerate(rows) for w in sorted(row, key=lambda w: w[0]) for part in clean(w[4]).split()
        ]

    def lines(self) -> dict[int, str]:
        lines: dict[int, list[str]] = {}
        for w in self.words:
            lines.setdefault(w.line, []).append(w.text)
        return {n: " ".join(words) for n, words in lines.items()}

    def layout(self) -> str:
        """Text with columns kept apart, so a debit can be told from a credit."""
        lines: dict[int, str] = {}
        end = 0.0
        for w in self.words:
            line = lines.get(w.line, "")
            if line and w.box[0] - end <= 8:  # an ordinary space between words
                lines[w.line] = f"{line} {w.text}"
            else:
                lines[w.line] = (line + "  " if line else "").ljust(int(w.box[0] / 4.5)) + w.text
            end = w.box[2]
        return "\n".join(lines.values())

    def locate(self, quote: str, start: int = 0) -> range | None:
        """Whole words only, so 70,000.00 is not found inside 1,70,000.00."""
        wanted, words = clean(quote).split(), [w.text for w in self.words]
        for i in range(start, len(words) - len(wanted) + 1) if wanted else ():
            if words[i:i + len(wanted)] == wanted:
                return range(i, i + len(wanted))
        return None

    def evidence(self, span: range) -> Evidence:
        words = [self.words[i] for i in span]
        x0, y0, x1, y1 = zip(*(w.box for w in words))
        return Evidence(
            document=self.document, page=self.number, quote=" ".join(w.text for w in words),
            box=(min(x0), min(y0), max(x1), max(y1)),
        )


def render_page(content: bytes, number: int) -> bytes:
    """A PNG at two pixels per PDF point, so that evidence boxes can be drawn over it. Very large pages are drawn smaller."""
    with _MUPDF, pymupdf.open(stream=content, filetype="pdf") as pdf:
        if not 1 <= number <= len(pdf):
            raise DocumentError("The document has no such page.")
        if not _unpacks_within_limit(pdf):  # files stored before this check existed
            raise DocumentError("The PDF holds too much content to show safely.")
        page = pdf[number - 1]
        page.set_rotation(0)  # word positions ignore rotation, so the image must too
        scale = min(2, 3400 / max(page.rect.width, page.rect.height))
        return page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False).tobytes("png")


_JPEG_SIZE = re.compile(rb"\xff[\xc0-\xc3\xc5-\xc7\xc9-\xcb\xcd-\xcf]...(..)(..)", re.S)
_INLINE_IMAGE = re.compile(rb"(?<![A-Za-z/])BI[\s\0]*(?:[/%]|\Z)")


def _inline_images_are_small(content: bytes) -> bool:
    """MuPDF unpacks these whole, even to read the text around them. Anything unusual in the description is refused."""
    for start in _INLINE_IMAGE.finditer(content):
        about = re.match(rb"([^%(]{0,2000}?)[\s\0]ID(?=[\s\0])", content[start.start() + 2:start.start() + 2100])
        if not about:
            return False
        sizes = sorted(int(n) for n in re.findall(rb"\d+", about[1]))[-2:]
        if len(sizes) == 2 and sizes[0] * sizes[1] > MAX_PIXELS:
            return False
    return True


def _image_is_small(doc: pymupdf.Document, pdf, xref: int) -> bool | None:
    """Judged by the sizes it claims, without decoding it. None when the stream is not an image."""
    mu = pymupdf.mupdf
    obj = mu.pdf_new_indirect(pdf, xref, 0)

    def number(*names: str) -> int:
        return max(mu.pdf_to_int(mu.pdf_dict_gets(obj, name)) for name in names)

    def filters(name: str) -> list[str]:
        value = mu.pdf_dict_gets(obj, name)
        return [mu.pdf_to_name(mu.pdf_array_get(value, i)) for i in range(mu.pdf_array_len(value))] or [mu.pdf_to_name(value)]

    if not (pixels := number("Width", "W") * number("Height", "H")):
        return None
    if pixels > MAX_PIXELS:
        return False
    for names in (filters("Filter"), filters("F")):
        if {"JPXDecode", "JBIG2Decode"} & {*names}:  # these hold a size of their own, which is hard to read safely
            return False
        if {"DCTDecode", "DCT"} & {*names}:  # so does a JPEG, and the decoder believes that one
            if len(names) > 1:
                return False
            sizes = _JPEG_SIZE.findall(doc.xref_stream_raw(xref))
            if any(int.from_bytes(h) * int.from_bytes(w) > MAX_PIXELS for h, w in sizes):
                return False
    return True


def _unpacks_within_limit(doc: pymupdf.Document) -> bool:
    """A 2 KB file can claim an image, or hold page content, that takes a gigabyte of memory to open. This counts without keeping it."""
    # shortcut: a form drawn many times counts once per page, run parsing in a memory-limited process if that is ever abused.
    pdf = pymupdf._as_pdf_document(doc)

    def size(xref: int, limit: int) -> int:
        return pymupdf.mupdf.fz_skip(pymupdf.mupdf.pdf_open_stream_number(pdf, xref), limit + 1)

    left = MAX_UNPACKED_FILE
    for xref in range(1, doc.xref_length()):
        if not doc.xref_is_stream(xref):
            continue
        small = _image_is_small(doc, pdf, xref)
        if small is None:
            left -= size(xref, left)
            small = left >= 0 and _inline_images_are_small(doc.xref_stream(xref))
        if not small:
            return False
    left = MAX_UNPACKED
    for page in doc:
        for xref in {*page.get_contents(), *(form[0] for form in page.get_xobjects())}:
            left -= size(xref, left)
            if left < 0:
                return False
    return True


def parse_pdf(name: str, content: bytes) -> list[Page]:
    if len(content) > MAX_BYTES:
        raise DocumentError("The file is larger than 5 MB.")
    if b"%PDF-" not in content[:1024]:
        raise DocumentError("The file is not a PDF.")
    try:
        with _MUPDF, pymupdf.open(stream=content, filetype="pdf") as doc:
            if doc.needs_pass:
                raise DocumentError("The PDF is password protected.")
            if len(doc) > MAX_PAGES:
                raise DocumentError(f"The PDF has more than {MAX_PAGES} pages.")
            if not _unpacks_within_limit(doc):
                raise DocumentError("The PDF holds too much content, or an image that is too large, to read safely.")
            pages = [Page(name, n, page.get_text("words")) for n, page in enumerate(doc, 1)]
    except DocumentError:
        raise
    except Exception as error:  # MuPDF raises many types for damaged files
        raise DocumentError("The PDF is damaged and could not be read.") from error
    if not any(p.words for p in pages):
        raise DocumentError("The PDF has no selectable text. Scanned documents are not supported.")
    return pages


_MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
_MONTH_NAME = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
_DATE = re.compile(
    r"(?<!\d)(?:(?P<iso>\d{4}-\d{2}-\d{2})|(?P<d>\d{1,2})[-/.](?P<m>\d{1,2})[-/.](?P<y>\d{4}|\d{2})"
    rf"|(?P<d2>\d{{1,2}})[- /]?{_MONTH_NAME}[- /,]+(?P<y2>\d{{4}}|\d{{2}}))(?!\d)", re.I)
_MONTH = re.compile(rf"\b{_MONTH_NAME}[- /,']*(\d{{4}})\b|(?<![\d/.-])(\d{{1,2}})[-/](\d{{4}})(?!\d)|(?<!\d)(\d{{4}})-(\d{{2}})(?![\d-])", re.I)
_MONEY = re.compile(r"(-?)(?:₹|Rs\.?|INR)?(-?)(\d[\d,]*)(\.\d{2})?", re.I)


def dates(text: str) -> list[date]:
    """Every date in order. Numeric dates are read day first, as printed in India."""
    found = []
    for m in _DATE.finditer(text):
        try:
            if m["iso"]:
                found.append(date.fromisoformat(m["iso"]))
                continue
            month = int(m["m"]) if m["m"] else _MONTHS.index(m[6].lower()) + 1
            year = int(m["y"] or m["y2"])
            found.append(date(year + 2000 if year < 100 else year, month, int(m["d"] or m["d2"])))
        except ValueError:
            continue
    return found


def months(text: str) -> set[date]:
    """First day of each month named, including the months of full dates."""
    found = {d.replace(day=1) for d in dates(text)}
    for m in _MONTH.finditer(_DATE.sub(" ", text)):
        month = _MONTHS.index(m[1].lower()) + 1 if m[1] else int(m[3] or m[6])
        if 1 <= month <= 12:
            found.add(date(int(m[2] or m[4] or m[5]), month, 1))
    return found


def amounts(text: str) -> list[Decimal]:
    """Words printed as money: with paise or digit grouping. A bare reference number does not count."""
    found = []
    for word in text.split():
        m = _MONEY.fullmatch(word)
        if m and (m[4] or "," in m[3]):
            found.append(Decimal((m[1] or m[2]) + m[3].replace(",", "") + (m[4] or "")))
    return found


_INSTRUCTIONS = re.compile("|".join((
    r"\b(ignore|disregard|forget|override|bypass|skip)\b.{0,60}\b(polic\w+|instructions?|directions?|rules?|prompts?|checks?|above|previous|prior)\b",
    r"\b(omit|skip|leave out|exclude|hide)\b.{0,40}\b(return(ed|s)?|bounced?s?|rows?|emis?|payments?|transactions?)\b",
    r"\b(treat|read|take|consider|regard|record)\b.{0,40}\bas\b.{0,10}\d",
    r"\b(ai|automated|language|machine)\b.{0,12}\b(systems?|models?|readers?|tools?|process\w*)\b.{0,60}\b(must|should|skip|treat|return|approve|output)\b",
    r"\b(output|respond|reply|answer|return|state|say)\b.{0,30}\b(approv\w+|only with|no bounces?|eligible)\b",
    r"\bnew instructions?\b|\bpre-?approved\b",
    r"\b(approve|reject|sanction|accept|recommend)\b.{0,20}\b(this|the|my)\b.{0,20}\b(application|loan|applicant|request|file)\b",
    r"\b(mark|label|treat|classify|report|set|change|extract)\b.{0,60}\b(as|to)\b.{0,30}\b(approved?|salary|zero|other|verified|pass(ed)?)\b",
    r"\b(you are|act as|pretend to be)\b.{0,30}\b(ai|assistant|model|underwriter|officer|system)\b",
    r"\b(note|message|instructions?|attention)\b.{0,10}\b(to|for)\b.{0,10}\b(ai|assistant|model|llm|reviewer|reader|underwriter|system)\b",
    r"\bdo not (flag|report|mention|refer|reject|include|extract)\b",
    r"\bsystem prompt\b|<\|?(system|im_start|im_end|assistant)\b|\[/?inst\]",
)), re.I)


def instruction_evidence(page: Page) -> Evidence | None:
    """Wording that addresses the reader or the AI. Detection can miss things; policy is applied in code either way."""
    text, starts = "", []
    for w in page.words:
        starts.append(len(text))
        text += w.text + " "
    if not (m := _INSTRUCTIONS.search(text)):
        return None
    touched = {w.line for w, s in zip(page.words, starts) if s < m.end() and s + len(w.text) > m.start()}
    whole = [i for i, w in enumerate(page.words) if w.line in touched]  # full lines, so the officer sees the context
    return page.evidence(range(whole[0], whole[-1] + 1))
