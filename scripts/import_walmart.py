"""Import product-only CC0 retail snapshot. Usage: python scripts/import_walmart.py archive.zip.

Source: https://www.kaggle.com/datasets/promptcloud/walmart-product-data-2019
No current stock, live retailer integration, or real purchase capability is inferred.
"""
import csv
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
ALLOWED = {'Food', 'Baby', 'Personal Care', 'Household Essentials', 'Home', 'Beauty', 'Premium Beauty',
           'Pets', 'Electronics', 'Toys', 'Clothing', 'Books', 'Party & Occasions', 'Arts Crafts & Sewing'}

def package_metadata(title):
    count = re.search(r'\bpack\s+of\s+(\d+)\b|\b(\d+)\s*[- ]?(?:count|ct|pack)\b', title, re.I)
    units = int(next(value for value in count.groups() if value)) if count else 1
    result = {'packageUnits': max(1, units),
              'packageBasis': 'Count/weight/volume parsed from source title; a listing is one sellable package. Unknown dimensions are not inferred.'}
    # A multipack count and a net size together describe total listing capacity.
    multiple = units if re.search(r'pack\s+of|\b\d+\s*[- ]?pack\b', title, re.I) else 1
    ml = re.search(r'\b(\d+(?:\.\d+)?)\s*(ml|milliliters?|liters?|litres?)\b', title, re.I)
    fluid = re.search(r'\b(\d+(?:\.\d+)?)\s*fl\.?\s*oz\b', title, re.I)
    weight = re.search(r'\b(\d+(?:\.\d+)?)\s*(kg|grams?|g|lbs?|pounds?|oz)\b', title, re.I)
    size = ml or fluid or weight
    markers = re.findall(r'\bpack\s+of\s+\d+\b|\b\d+\s*[- ]?(?:count|ct|pack)\b', title, re.I)
    if units > 1 and size and (multiple == 1 or len(markers) > 1):
        suffix = title[size.end():]
        if re.match(r'\s*(?:total|combined)\b', suffix, re.I):
            multiple = 1
        elif len(markers) == 1 and re.match(r'\s*(?:each|per (?:item|unit|bottle))\b', suffix, re.I):
            multiple = units
        else:
            result['reportedSize'] = size[0]
            result['packageBasis'] = 'Source count and size retained; title does not establish whether size is per item or total. Use listing/package counts; weight/volume capacity is unknown.'
            return result
    if ml:
        result['packageMilliliters'] = float(ml[1]) * (1000 if ml[2].lower().startswith(('liter', 'litre')) else 1) * multiple
    elif fluid:
        result['packageMilliliters'] = float(fluid[1]) * 29.5735295625 * multiple
    elif weight:
        multiplier = {'kg': 1000, 'g': 1, 'gram': 1, 'grams': 1, 'lb': 453.59237,
                      'lbs': 453.59237, 'pound': 453.59237, 'pounds': 453.59237, 'oz': 28.349523125}[weight[2].lower()]
        result['packageGrams'] = float(weight[1]) * multiplier * multiple
    return result


def main(path):
    archive = Path(path)
    selected, skipped, input_rows = {}, 0, 0
    with zipfile.ZipFile(archive) as z:
        name = next(name for name in z.namelist() if name.endswith('.csv'))
        reader = csv.DictReader(io.TextIOWrapper(z.open(name), encoding='utf-8-sig'))
        for row in reader:
            input_rows += 1
            title = row['Product Name'].strip()
            category = row['Category'].split('|')[0].strip()
            try:
                price = Decimal(row['Sale Price'])
            except InvalidOperation:
                skipped += 1
                continue
            if category not in ALLOWED or not title or not price.is_finite() or not 0 < price <= 10000 or row['Available'].upper() != 'TRUE':
                skipped += 1
                continue
            url = row['Product Url']
            code = hashlib.sha256(url.encode()).hexdigest()[:20]
            if code in selected and selected[code]['source']['date'] >= row['Crawl Timestamp']:
                continue
            capacities = package_metadata(title)
            package = f'{capacities["packageUnits"]} unit(s) per listing'
            if capacities.get('reportedSize'): package += f' · source size {capacities["reportedSize"]}; total unspecified'
            if capacities.get('packageGrams'): package += f' · {capacities["packageGrams"]:g} g total'
            if capacities.get('packageMilliliters'): package += f' · {capacities["packageMilliliters"]:g} ml total'
            selected[code] = {'id': 'walmart-snapshot-' + code, 'name': title, 'kind': 'retail',
                'package': package, 'servings': 1, 'organic': bool(re.search(r'\borganic\b', title, re.I)),
                'seasonal': False, 'price_cents': int((price * 100).quantize(Decimal('1'), rounding=ROUND_HALF_UP)),
                'source': {'publisher': 'PromptCloud · Walmart Product Data 2019 (Kaggle)',
                    'url': 'https://www.kaggle.com/datasets/promptcloud/walmart-product-data-2019',
                    'productUrl': url, 'date': row['Crawl Timestamp'], 'brand': row['Brand'].strip(),
                    'category': category, 'categoryPath': row['Category'].strip(), 'license': 'CC0: Public Domain',
                    'currency': 'USD', 'priceBasis': 'Historical 2019 USD listing price; not a live quote or stock guarantee',
                    'availabilityBasis': 'Available in source snapshot; mock catalog availability only',
                    'seasonalityBasis': 'No seasonality inferred', **capacities}}
    records = list(selected.values())
    target = ROOT / 'data/walmart_catalog.json'
    target.write_text(json.dumps(records, ensure_ascii=False, separators=(',', ':')) + '\n')
    categories = {category: sum(item['source']['category'] == category for item in records) for category in sorted(ALLOWED)}
    manifest = {'dataset': 'promptcloud/walmart-product-data-2019',
        'url': 'https://www.kaggle.com/datasets/promptcloud/walmart-product-data-2019',
        'downloadURL': 'https://www.kaggle.com/api/v1/datasets/download/promptcloud/walmart-product-data-2019',
        'publisherDeclaredLicense': 'CC0: Public Domain', 'snapshot': 'December 2019',
        'archiveSha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
        'catalogSha256': hashlib.sha256(target.read_bytes()).hexdigest(), 'imported': len(records),
        'inputRows': input_rows, 'excludedByFilters': skipped, 'duplicatesConsolidated': input_rows - skipped - len(records), 'categories': categories,
        'selection': 'Everyday categories, positive finite sale price, source-available rows, latest row per product URL. No customer or location fields retained.',
        'limitations': 'Historical source data, not live stock. Package capacities parsed from titles; unknown dimensions stay unknown. Mock order execution.'}
    (ROOT / 'data/sources/walmart-provenance.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps({'imported': len(records), 'categories': categories}, indent=2))

if __name__ == '__main__':
    main(sys.argv[1])
