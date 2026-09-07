"""CCSS DECAFF wire format 01/07/2012, retrieved 2026-09-04.

https://ccss.public.lu/dam-assets/seculine/traces/ccss-seculine-trace-DECAFF.pdf
The agent determines applicability and supplies actual source facts, including
RNPP country and occupation codes. No current master data or defaults invent them.
"""

from .seculine import day, digits, flag, header, integer, records, text, wire

SOURCE_URL = "https://ccss.public.lu/dam-assets/seculine/traces/ccss-seculine-trace-DECAFF.pdf"
FORMAT_VERSION = "01/07/2012"


def generate_decaff(payload):
    """Generate entries, exits, date corrections and entry cancellations.

    Each record explicitly supplies action 1..5 and address. Entry fields use
    the names below; action 3/4 additionally supplies original_date. Action 5
    supplies the original entry facts, not today's employee data.
    """
    output = [header(payload)]
    identities = set()
    for index, row in enumerate(records(payload)):
        try:
            action = row.get("action")
            if action not in ("1", "2", "3", "4", "5"):
                raise ValueError("action: expected 1..5")
            employer = digits(row.get("employer_matricule"), "employer_matricule", 13)
            employee = digits(row.get("employee_matricule"), "employee_matricule", 13)
            address = [digits(row.get("country_code"), "country_code (RNPP)", 3)]
            for field, length, blank in (("postal_code", 5, False), ("locality", 24, False),
                                         ("house_number", 4, True), ("street", 20, True)):
                address.append(text(row.get(field), field, length, blank=blank))
            fields = [action, employer, employee, *address]
            if action in ("2", "4"):
                event_date = day(row.get("exit_date"), "exit_date")
                reason = row.get("exit_reason")
                if reason not in ("1", "2", "3", "5", "6", "9"):
                    raise ValueError("exit_reason: expected 1, 2, 3, 5, 6 or 9")
                fields.extend([event_date, reason,
                               text(row.get("internal_reference", ""), "internal_reference", 30, blank=True)])
            else:
                occupation = text(row.get("occupation"), "occupation", 20)
                citp = digits(row.get("citp_code"), "citp_code", 4)
                regime = row.get("regime")
                if regime not in ("01", "03", "05", "10", "11", "12", "13", "14", "16"):
                    raise ValueError("regime: unsupported CCSS occupation regime")
                hours = integer(row.get("weekly_hours"), "weekly_hours", 99)
                contract = row.get("contract_type")
                if contract not in ("", "A", "D", "E", "O"):
                    raise ValueError("contract_type: explicit blank (CDI), A, D, E or O required")
                event_date = day(row.get("entry_date"), "entry_date")
                trial = day(row.get("trial_end"), "trial_end", blank=True)
                end = day(row.get("contract_end"), "contract_end", blank=True)
                if contract in ("D", "E", "O") and not end:
                    raise ValueError("contract_end: required for fixed-term/student/occasional contracts")
                if (trial and trial < event_date) or (end and end < event_date) or (trial and end and trial > end):
                    raise ValueError("contract dates: invalid chronological order")
                countries = [flag(row.get("work_" + country), "work_" + country)
                             for country in ("lu", "be", "de", "fr", "nl", "other")]
                if not any(countries):
                    raise ValueError("work countries: at least one required")
                postcode = text(row.get("work_postal_code"), "work_postal_code", 5, blank=not bool(countries[0]))
                locality = text(row.get("work_locality"), "work_locality", 24, blank=not bool(countries[0]))
                pension = row.get("public_pension_regime")
                if pension not in ("", "S", "T"):
                    raise ValueError("public_pension_regime: explicit blank, S or T required")
                unlimited = flag(row.get("unlimited_salary_continuation"), "unlimited_salary_continuation")
                if regime in ("01", "03", "05") and (pension or unlimited):
                    raise ValueError("public-sector fields cannot apply to a private-sector regime")
                fields.extend([occupation, citp, regime, hours, contract, event_date, trial, end,
                               *countries, postcode, locality,
                               flag(row.get("business_permit_holder"), "business_permit_holder"),
                               integer(row.get("ownership_percent"), "ownership_percent", 100),
                               flag(row.get("director"), "director"), unlimited, pension,
                               "", "", "", text(row.get("internal_reference", ""), "internal_reference", 30, blank=True)])
            if action in ("3", "4"):
                original = day(row.get("original_date"), "original_date")
                if original == event_date:
                    raise ValueError("original_date: DECAFF correction requires a changed entry/exit date")
                fields.append(original)
            identity = (action, employer, employee, event_date)
            if identity in identities:
                raise ValueError("duplicate affiliation event")
            identities.add(identity)
            output.append(fields)
        except ValueError as exc:
            raise ValueError(f"records[{index}]: {exc}") from exc
    return wire(output)
