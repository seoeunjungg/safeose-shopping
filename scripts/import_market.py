"""Rebuild the real-price catalog from the bundled USDA report (pdfplumber needed).

Run with a Python environment containing pdfplumber. Input is a fixed public
report; never guess prices or use a last-week column when this-week is absent.
"""
import hashlib
import json
import math
from pathlib import Path
import re
import pdfplumber

ROOT = Path(__file__).resolve().parents[1]
source = ROOT / 'data/sources/usda-retail.pdf'
items = []
# Per-pound fruit is offered as an explicit app-defined 1 lb portion.
loose_pattern = re.compile(r'^(Bananas|Grapes)\s+(?:(.*?)\s+)?per lb\s+([\d,]+)\s+(\d+\.\d{2})(?:\s|$)')
pattern = re.compile(
    r'^(Potatoes|Carrots|Onions, Dry|Tomatoes|Apples|Pears|Oranges|Blueberries|Strawberries|Cranberries|Raspberries|Tangerines/Mandarins|Clementines)\s+'
    r'(?:(.*?)\s+)?(\d+(?:\.\d+)?)\s+(lb|oz)\s+(bag|package)\s+([\d,]+)\s+(\d+\.\d{2})(?:\s|$)')
with pdfplumber.open(source) as pdf:
    assert 'Fri Nov 20, 2026' in pdf.pages[0].extract_text(), 'Unexpected report snapshot'
    for page_number, organic in [(4, False), (5, False), (6, False), (7, False), (8, False), (9, False), (24, True)]:
        page = pdf.pages[page_number - 1]
        # This-week price is a fixed PDF column. Text alone can shift a last-week
        # value into its place when current ads are absent, so require its x position.
        current_week = page.crop((0, 0, 433, page.height)).extract_text()
        for line in current_week.splitlines():
            match = pattern.match(line)
            loose = loose_pattern.match(line)
            if match:
                fruit, variety, weight, unit, pack, ads, price = match.groups()
            elif loose:
                fruit, variety, ads, price = loose.groups()
                weight, unit, pack = '1', 'lb', 'portion (app-defined)'
            else:
                continue
            kind = {'Tangerines/Mandarins': 'mandarins', 'Clementines': 'mandarins', 'Onions, Dry': 'onions'}.get(fruit, fruit.lower())
            grams = float(weight) * (453.59237 if unit == 'lb' else 28.349523125)
            title = ('Organic ' if organic else '') + fruit + (' · ' + variety if variety else '')
            identifier = 'usda-20261120-' + hashlib.sha256((str(organic) + line).encode()).hexdigest()[:12]
            item = {'id': identifier, 'name': title, 'kind': kind,
                    'package': f'{weight} {unit} {pack}', 'servings': math.floor(grams / 150),
                    'organic': organic, 'seasonal': kind in {'apples', 'pears', 'cranberries'},
                    'price_cents': int(round(float(price) * 100)),
                    'source': {'publisher': 'USDA Agricultural Marketing Service', 'date': '2026-11-20',
                               'url': 'https://www.ams.usda.gov/mnreports/fvwretail.pdf', 'page': page_number,
                               'row': line, 'advertisementCount': int(ads.replace(',', '')),
                               'priceBasis': 'National weighted-average advertised price; not a store quote',
                               'packageGrams': grams,
                               'category': 'Groceries',
                               'foodGroup': 'vegetables' if kind in {'potatoes', 'carrots', 'onions', 'tomatoes'} else 'fruit',
                               'packageBasis': 'App-defined 1 lb portion at reported per-lb price' if loose else 'Reported bag/package size',
                               'servingAssumption': '150 g per serving, whole packages rounded up',
                               'seasonalityBasis': 'App-defined November subset: apples, pears, cranberries; not a report field'}}
            if item['servings'] > 0:
                items.append(item)
(ROOT / 'data/market_catalog.json').write_text(json.dumps(items, indent=2) + '\n')
(ROOT / 'data/sources/provenance.json').write_text(json.dumps({
    'publisher': 'USDA AMS', 'report': 'Weekly Grocery Store Specialty Crops Feature Activity',
    'reportDate': '2026-11-20', 'sourceURL': 'https://www.ams.usda.gov/mnreports/fvwretail.pdf',
    'retrievedDate': '2026-11-24', 'sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
    'selectedRecords': len(items),
    'selection': 'Explicit lb/oz bags/packages of fruit and vegetables plus per-lb grapes/bananas as app-defined 1 lb portions; current prices on pages 4–9,24.',
    'notIncluded': 'Live inventory, retailer SKUs, tax, shipping. Seasonality and servings are app assumptions.'
}, indent=2) + '\n')
print(f'Imported {len(items)} market records ({sum(item["organic"] for item in items)} organic).')
