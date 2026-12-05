"""Import a small, attributed product-only UCI subset; never retain customer/invoice IDs.

Download https://archive.ics.uci.edu/static/public/352/online+retail.zip and pass its
path as the first argument. Requires openpyxl. USD demo prices use a declared
scenario rate, NOT a current exchange rate or current retail quote.
"""
import hashlib
import json
from pathlib import Path
import sys
import zipfile
from decimal import Decimal, ROUND_HALF_UP
import openpyxl

ROOT = Path(__file__).resolve().parents[1]
SELECTED = {
    '21035': ('tea_towels', 'Household', 2), '22900': ('tea_towels', 'Household', 2),
    '22480': ('tea_towels', 'Household', 1),
    '21980': ('tissues', 'Personal care', 12), '21986': ('tissues', 'Personal care', 12),
    '22616': ('tissues', 'Personal care', 12),
    '20966': ('bath_sponges', 'Personal care', 1), '20963': ('bath_sponges', 'Personal care', 1),
    '20961': ('bath_sponges', 'Personal care', 1),
    '20754': ('washing_gloves', 'Household', 1), '20752': ('washing_gloves', 'Household', 1),
    '20751': ('washing_gloves', 'Household', 1), '22979': ('dish_brushes', 'Household', 1),
    '23077': ('lip_gloss', 'Personal care', 1), '23076': ('lip_gloss', 'Personal care', 1),
    '23078': ('lip_gloss', 'Personal care', 1),
}
archive = Path(sys.argv[1])
records = {}
with zipfile.ZipFile(archive) as z:
    with z.open('Online Retail.xlsx') as source:
        workbook = openpyxl.load_workbook(source, read_only=True, data_only=True)
        for row in workbook.active.iter_rows(min_row=2, values_only=True):
            invoice, code, description, quantity, date, price = row[:6]
            code = str(code)
            if code not in SELECTED or code in records or str(invoice).startswith('C') or quantity <= 0 or price <= 0 or not description:
                continue
            kind, category, units = SELECTED[code]
            # A deliberately fixed simulation convention, not a market FX rate.
            cents = int((Decimal(str(price)) * Decimal('1.25') * 100).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
            records[code] = {'id': 'uci-' + code.lower(), 'name': description.strip().title(), 'kind': kind,
                'package': f'{units} unit' + ('s per pack' if units > 1 else ''), 'servings': 1,
                'organic': False, 'seasonal': False, 'price_cents': cents,
                'source': {'publisher': 'UCI Machine Learning Repository · Chen (2015)',
                    'url': 'https://archive.ics.uci.edu/dataset/352/online-retail', 'date': str(date.date()),
                    'stockCode': code, 'description': description.strip(), 'category': category,
                    'packageUnits': units, 'sourceUnitPrice': str(price), 'sourceCurrency': 'GBP',
                    'priceBasis': 'Historical GBP observation × illustrative 1.25 USD/GBP; demo price, not a live quote',
                    'scenarioUsdPerGbp': '1.25', 'license': 'CC BY 4.0',
                    'packageBasis': 'Pack count parsed from the product description; glove unit is one pair',
                    'seasonalityBasis': 'Not applicable'}}
assert records.keys() == SELECTED.keys(), 'Expected selected stock codes missing'
(ROOT / 'data/retail_catalog.json').write_text(json.dumps(list(records.values()), indent=2) + '\n')
(ROOT / 'data/sources/uci-provenance.json').write_text(json.dumps({
    'url': 'https://archive.ics.uci.edu/static/public/352/online+retail.zip',
    'sha256': hashlib.sha256(archive.read_bytes()).hexdigest(), 'license': 'CC BY 4.0',
    'citation': 'Chen, D. (2015). Online Retail. UCI. https://doi.org/10.24432/C5BW33',
    'selection': 'First positive, non-cancelled price for each selected stock code; product-only fields retained.',
    'priceConvention': 'Historical GBP × fixed illustrative 1.25 USD/GBP, rounded half-up to cents. Not a real-time FX rate.',
    'count': len(records)}, indent=2) + '\n')
print(f'Imported {len(records)} product-only UCI records.')
