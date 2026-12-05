"""Idempotent synthetic-data bootstrap; never resets tasks or orders."""
import json
from .config import ROOT, ALICE, BOB
from .database import Database, Shopper, PaymentReference, Product, ProductSource, ProductSearch

def seed(database: Database, catalog="synthetic"):
    database.initialize()
    with database.sessions.begin() as db:
        for subject, name in [(ALICE, "Alice"), (BOB, "Bob")]:
            if db.get(Shopper, subject) is None:
                db.add(Shopper(subject=subject, name=name, limit_cents=5000))
        db.flush()
        for subject, name in [(ALICE, "alice"), (BOB, "bob")]:
            reference = "mock_" + name
            if db.get(PaymentReference, reference) is None:
                db.add(PaymentReference(reference=reference, owner=subject))
        filename = "market_catalog.json" if catalog == "market" else "catalog.json"
        records = json.loads((ROOT / "data" / filename).read_text())
        if catalog == 'market':
            records += json.loads((ROOT / 'data/retail_catalog.json').read_text())
        if catalog == 'market' and (ROOT / 'data/walmart_catalog.json').exists():
            records += json.loads((ROOT / 'data/walmart_catalog.json').read_text())
        active_ids = {item['id'] for item in records}
        from sqlalchemy import select
        from .product_search import indexed_text
        products = {product.id: product for product in db.scalars(select(Product))}
        sources = {source.product_id: source for source in db.scalars(select(ProductSource))}
        entries = {entry.product_id: entry for entry in db.scalars(select(ProductSearch))}
        for product in products.values():
            product.available = product.id in active_ids
        for record in records:
            item = {key: value for key, value in record.items() if key != 'source'}
            if item['id'] not in products:
                product = Product(**item, available=True)
                db.add(product)
                products[product.id] = product
            else:
                products[item['id']].available = True
        db.flush()  # Insert parent rows once, not once per product.
        for record in records:
            identifier, provenance = record['id'], record.get('source')
            if provenance:
                metadata = json.dumps(provenance)
                if identifier not in sources:
                    db.add(ProductSource(product_id=identifier, metadata_json=metadata))
                elif sources[identifier].metadata_json != metadata:
                    sources[identifier].metadata_json = metadata
            category = (provenance or {}).get('category', 'Groceries')
            category = {'Groceries': 'Food', 'Household': 'Household Essentials', 'Personal care': 'Personal Care'}.get(category, category)
            brand = (provenance or {}).get('brand', '')
            text = indexed_text(record['name'], brand)
            if identifier not in entries:
                db.add(ProductSearch(product_id=identifier, search_text=text, category=category, brand=brand))
            else:
                entry = entries[identifier]
                entry.search_text, entry.category, entry.brand = text, category, brand



if __name__ == "__main__":
    from .config import Settings
    settings = Settings()
    seed(Database(settings.database_url), settings.catalog)
