"""Compile pinned public field/rule resources; no network or client input."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / 'odoo_addons/l10n_lu_ecdf_base/resources/forms'
for source in sorted(ROOT.glob('*-rules.txt')):
    form, year, _ = source.stem.rsplit('-', 2)
    text = source.read_text()
    types = dict(re.findall(r'^\s*(\d{2,4})\s+([NICＡAC])\s', text, re.M))
    # Remove the table's left columns before joining wrapped arithmetic rules.
    clean = re.sub(r'^\s*\d{2,4}\s+[NICA]\s+', '', text, flags=re.M)
    clean = ' '.join(clean.split())
    formulas = {}
    for key, expression in re.findall(r'Champ (\d+) = champs \(([^)]+)\)', clean):
        if not re.fullmatch(r'[\d +\-]+', expression):
            raise ValueError((source, key, expression))
        formulas[key] = re.findall(r'([+-]?)\s*(\d+)', expression)
    aliases = dict(re.findall(r'Champ (\d+) = champ (\d+)\b', clean))
    required = re.findall(r'Champ (\d+) est obligatoire(?! si)', clean)
    conditional_required = {key: re.findall(r'\d+', refs) for key, refs in re.findall(r'Champ (\d+) est obligatoire si un des champs suivants est renseigné : ([\d, ]+)', clean)}
    ranges = {key: [lo, hi or None] for key, lo, hi in re.findall(
        r'Champ (\d+) : ([\d,]+) <= valeur(?: <= ([\d,]+))?', clean)}
    forbidden = re.findall(r'Champ (\d+) doit être vide', clean)
    rates = {}
    fieldlist = ROOT / f'{form}-{year}.fieldlist'
    if form.startswith('TVA'):
        for line in fieldlist.read_text().splitlines():
            if line.startswith('III.'):
                break  # Later annex stock columns are opening/closing balances, not VAT pairs.
            match = re.search(r';(\d+(?:,\d+)?)%;(\d+);(\d+)', line)
            if match:
                rate, base, tax = match.groups()
                rates[base] = [tax, rate.replace(',', '.')]
    profile = dict(type=form, year=int(year), model='1', fields=types,
                   formulas=formulas, aliases=aliases, required=required,
                   ranges=ranges, forbidden=forbidden, rates=rates, conditional_required=conditional_required)
    (ROOT / f'{form}-{year}.json').write_text(json.dumps(profile,indent=2,sort_keys=True)+'\n')
    print(form,year,len(types),'fields',len(formulas),'formulas',len(rates),'rate pairs')
