"""Evidence-only PDF bank extraction. No balances or exchange rates are calculated.

Recognized layouts are transaction blocks and conventional date/description/
amount tables. Recognition is explicit and independent of bank or customer names.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

import pdfplumber

MONEY = re.compile(r"-?(?:\d{1,3}(?:,\d{3})+|\d+)\.\d{2}\Z")
TABLE_MONEY = re.compile(r"[+-]?(?:\d{1,3}(?:[,.]\d{3})+|\d+)[,.]\d{2}\Z")
DATE = r"\d{1,2} [A-Za-z]+ \d{4}"
TRANSACTION = re.compile(rf"^({DATE})\b.*?\bTransaction: ([A-Z_]+-[A-Za-z0-9-]+)(?: Reference: (.*))?$")
TABLE_DATE = re.compile(rf"^(\d{{4}}-\d{{2}}-\d{{2}}|\d{{1,2}}[/.]\d{{1,2}}[/.]\d{{4}}|{DATE})(?:\s|$)")


def table_rows(pdf, currency):
    """Map only explicit headers and right-aligned amount cells, preserving text.

    Debit/credit labels supply a sign, never an amount calculation. Numeric dates
    remain source literals for the existing date policy to validate downstream.
    """
    aliases = {"amount": "amount", "montant": "amount", "betrag": "amount",
               "debit": "debit", "débit": "debit", "soll": "debit",
               "credit": "credit", "crédit": "credit", "haben": "credit",
               "balance": "balance", "solde": "balance", "saldo": "balance"}
    rows, columns = [], None
    description_start = None
    previous_bottom = None
    for page in pdf.pages:
        columns = None
        description_start = None
        previous_bottom = None
        for line in page.extract_text_lines():
            text = line["text"]
            words = pdfplumber.utils.extract_words(line["chars"], x_tolerance=1)
            labels = {w["text"].casefold() for w in words}
            if labels & {"date", "datum"} and labels & {"description", "reference", "référence", "libellé", "buchungstext"}:
                description_start = next(w["x0"] for w in words if w["text"].casefold() in {"description", "reference", "référence", "libellé", "buchungstext"})
                columns = [(aliases[w["text"].casefold()], w["x0"]) for w in words if w["text"].casefold() in aliases]
                if not (any(k == "amount" for k, _ in columns) or {"debit", "credit"}.issubset(k for k, _ in columns)):
                    raise ValueError("bank_pdf_amount_header_unsupported")
                if len({k for k, _ in columns}) != len(columns):
                    raise ValueError("bank_pdf_duplicate_columns")
                continue
            if columns is None or line["top"] > page.height - 30:
                continue
            date = TABLE_DATE.match(text)
            if not date:
                if line["top"] > page.height - 50 and line["x0"] < description_start:
                    continue  # full-width page footer outside the description column
                if text.casefold().startswith(("opening balance", "closing balance", "balance brought", "solde ", "saldo ")):
                    columns = None
                    continue
                if text.casefold().startswith("page ") or not text.strip():
                    continue
                # A wrapped description stays inside the description column and
                # immediately follows a dated row on the same page. Numeric
                # continuation cells and unrelated footers require recovery.
                if rows and rows[-1]["page"] == page.page_number and previous_bottom is not None and \
                   0 <= line["top"] - previous_bottom <= 30 and \
                   all(w["x0"] >= description_start - 3 and w["x1"] < columns[0][1] for w in words):
                    rows[-1]["description"] += " " + text
                    rows[-1]["quote"] += "\n" + text
                    rows[-1]["bbox"][3] = line["bottom"]
                    previous_bottom = line["bottom"]
                    continue
                raise ValueError("bank_pdf_table_continuation_requires_review")
            values, numeric_words = {}, []
            for word in words:
                if not TABLE_MONEY.fullmatch(word["text"]):
                    continue
                # Headers may be left aligned while amounts are right aligned.
                # Partition by the next column's start, rather than requiring
                # an amount to end within 18 points of its header's end.
                if word["x1"] < columns[0][1]:
                    continue
                matches = [kind for i, (kind, start) in enumerate(columns)
                           if (i == 0 or word["x1"] >= start) and
                           (i == len(columns) - 1 or word["x1"] < columns[i+1][1])]
                if len(matches) != 1:
                    raise ValueError("bank_pdf_amount_columns_ambiguous")
                kind = matches[0]
                if kind in values:
                    raise ValueError("bank_pdf_extra_amount_cell")
                values[kind] = word["text"]
                numeric_words.append(word)
            populated = [k for k in ("amount", "debit", "credit") if k in values]
            if len(populated) != 1:
                raise ValueError("bank_pdf_movement_amount_ambiguous")
            kind = populated[0]
            literal = values[kind]
            if kind == "credit" and literal.startswith("-"):
                raise ValueError("bank_pdf_credit_sign_conflict")
            amount = ("-" + literal.lstrip("+")) if kind == "debit" and not literal.startswith("-") else literal
            rest = " ".join(w["text"] for w in words if w["x1"] < columns[0][1])
            description = rest[len(date[1]):].strip()
            if not description:
                raise ValueError("bank_pdf_description_missing")
            rows.append(dict(date=date[1], description=description, amount=amount, amount_literal=literal,
                             direction_column=kind, balance=values.get("balance"), transaction_id=None,
                             reference="", metadata="", quote=text, page=page.page_number,
                             bbox=[line["x0"], line["top"], line["x1"], line["bottom"]]))
            previous_bottom = line["bottom"]
        if description_start is None:
            raise ValueError("bank_pdf_page_table_header_missing")
    if not rows:
        raise ValueError("bank_pdf_layout_unsupported")
    return rows


def extract(path: Path, expected_hash: str) -> dict:
    if path.stat().st_size > 32 * 1024 * 1024:
        raise ValueError("bank_pdf_size_limit")
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected_hash:
        raise ValueError("bank_pdf_source_hash_mismatch")
    with pdfplumber.open(path) as pdf:
        if not 1 <= len(pdf.pages) <= 100:
            raise ValueError("bank_pdf_page_limit")
        first = pdf.pages[0].extract_text() or ""
        currency = re.search(r"^([A-Z]{3}) statement$", first, re.M) or re.search(r"(?:Currency|Devise|Währung):? ([A-Z]{3})\b", first)
        currency = currency or re.search(r"(?i:Compte|Account|Konto)[^\n]*?\b([A-Z]{3})\b", first)
        if not currency:
            raise ValueError("bank_pdf_layout_unsupported")
        if "Description Incoming Outgoing" not in first:
            return {"profile": "dated-amount-table-v1", "currency": currency[1],
                    "rows": table_rows(pdf, currency[1]), "pages": len(pdf.pages), "sourceSha256": expected_hash}
        rows, pending = [], None
        boundary = None
        marker_count = 0
        for page in pdf.pages:
            for line in page.extract_text_lines():
                text = line["text"]
                if text == "Description Incoming Outgoing":
                    words = pdfplumber.utils.extract_words(line["chars"], x_tolerance=1)
                    boundary = next(w["x0"] for w in words if w["text"] == "Incoming")
                    continue
                if boundary is None or line["top"] > page.height - 30:
                    continue
                if "Transaction:" in text:
                    marker_count += 1
                    match = TRANSACTION.fullmatch(text)
                    if not match or pending is None:
                        raise ValueError("bank_pdf_transaction_group_ambiguous")
                    pending.update(date=match[1], transaction_id=match[2], reference=match[3] or "", metadata=text)
                    pending["quote"] += "\n" + text
                    rows.append(pending)
                    pending = None
                    continue
                words = pdfplumber.utils.extract_words(line["chars"], x_tolerance=1)
                amounts = [w for w in words if w["x1"] >= boundary and MONEY.fullmatch(w["text"])]
                if len(amounts) == 2:
                    if pending is not None:
                        raise ValueError("bank_pdf_transaction_metadata_missing")
                    amount, balance = amounts
                    # Both must be separate right-side cells, beyond the description.
                    description = " ".join(w["text"] for w in words if w["x1"] < amount["x0"])
                    if not description or balance["x0"] <= amount["x1"]:
                        raise ValueError("bank_pdf_amount_columns_ambiguous")
                    pending = dict(description=description, amount=amount["text"], balance=balance["text"], quote=text,
                                   page=page.page_number, bbox=[line["x0"], line["top"], line["x1"], line["bottom"]])
                elif amounts:
                    # Header/closing-balance lines are not movements; in an active
                    # row any extra numeric cell is unsafe to silently discard.
                    if pending is not None:
                        raise ValueError("bank_pdf_extra_amount_cell")
                elif pending is not None:
                    if text.startswith(("Wise is the trading name", "Need help?")):
                        raise ValueError("bank_pdf_incomplete_row")
                    pending["description"] += " " + text
                    pending["quote"] += "\n" + text
        if pending is not None or not rows or marker_count != len(rows):
            raise ValueError("bank_pdf_incomplete_transactions")
        # Refunds/reversals can reuse the original card transaction identifier.
        # Preserve every occurrence; downstream economic identity resolution
        # decides duplicates from the complete movement, never from this ID alone.
        return {"profile": "dated-transaction-block-v1", "currency": currency[1], "rows": rows,
                "pages": len(pdf.pages), "sourceSha256": expected_hash}


def main() -> None:
    request = json.load(sys.stdin)
    try:
        result = extract(Path(request["path"]), request["sourceSha256"])
    except (ValueError, OSError) as error:
        result = {"status": "unresolved", "reason": str(error)}
    print(json.dumps(result))


if __name__ == "__main__":
    main()
