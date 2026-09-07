"""CCSS DECMAL 01/08/2008, retrieved 2026-09-04.

https://ccss.public.lu/dam-assets/seculine/traces/ccss-seculine-trace-DECMAL.pdf
One row per continuous incapacity within one calendar month. Deletion removes
ALL records of an employer/employee/month; a correction must resend the full month.
"""

from datetime import date

from .seculine import day, digits, header, integer, records, text, wire

SOURCE_URL = "https://ccss.public.lu/dam-assets/seculine/traces/ccss-seculine-trace-DECMAL.pdf"
FORMAT_VERSION = "01/08/2008"


def generate_decmal(payload):
    """Serialize explicit source facts. `prepared_on` is ISO date, not inferred.

    Header: subscriber_matricule, seculine_id. Records: action (1=create,
    2=delete), employer_matricule, employee_matricule, period (YYYYMM),
    incapacity_type (1..5), start/end (YYYYMMDD; end may be empty or 00000000
    for an ongoing absence), hours (integer), optional internal_reference.
    Deletion requires complete_month_replacement=true as an explicit assertion
    that all retained periods are included, including an intentionally empty month.
    """
    output = [header(payload)]
    try:
        prepared = date.fromisoformat(payload["prepared_on"])
    except (KeyError, ValueError, TypeError) as exc:
        raise ValueError("prepared_on: ISO preparation date required") from exc
    previous = prepared.replace(day=1)
    seen = set()
    created = set()
    deleted = set()
    for index, row in enumerate(records(payload)):
        try:
            employer = digits(row.get("employer_matricule"), "employer_matricule", 13)
            employee = digits(row.get("employee_matricule"), "employee_matricule", 13)
            period = digits(row.get("period"), "period", 6)
            try:
                period_date = date(int(period[:4]), int(period[4:]), 1)
            except ValueError as exc:
                raise ValueError("period: invalid YYYYMM") from exc
            if period_date >= previous:
                raise ValueError("period: current/future month is a review preview, not DECMAL")
            key = (employer, employee, period)
            action = row.get("action")
            if action == "2":
                if row.get("complete_month_replacement") is not True:
                    raise ValueError("complete_month_replacement: explicitly confirm month-wide deletion and full replacement")
                if key in created or key in deleted:
                    raise ValueError("deletion must occur once, before all replacement periods")
                if any(row.get(k) not in (None, "") for k in ("incapacity_type", "start", "end", "hours")):
                    raise ValueError("deletion must not contain individual absence fields")
                deleted.add(key)
                output.append([action, employer, employee, period, "", "", "", "", ""])
                continue
            if action != "1":
                raise ValueError("action: expected 1 (create) or 2 (delete)")
            kind = row.get("incapacity_type")
            if kind not in ("1", "2", "3", "4", "5"):
                raise ValueError("incapacity_type: expected 1..5; parental leave is not DECMAL")
            start = day(row.get("start"), "start")
            end = row.get("end")
            if end != "00000000":
                end = day(end, "end", blank=True)
            if start[:6] != period or (end not in ("", "00000000") and (end[:6] != period or end < start)):
                raise ValueError("dates: ordered dates within the declared month required; split cross-month absences")
            hours = integer(row.get("hours"), "hours", 999)
            identity = (*key, kind, start, end)
            if identity in seen:
                raise ValueError("duplicate incapacity record")
            seen.add(identity)
            created.add(key)
            output.append([action, employer, employee, period, kind, start, end, hours,
                           text(row.get("internal_reference", ""), "internal_reference", 30, blank=True)])
        except ValueError as exc:
            raise ValueError(f"records[{index}]: {exc}") from exc
    return wire(output)
