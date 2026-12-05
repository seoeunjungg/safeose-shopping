"""Catalog selection and conservative size semantics for source-only metadata."""
import pytest
from scripts.import_walmart import package_metadata
from test_shopping import system
from test_conversation import chat, start

@pytest.mark.parametrize('title,units', [
    ('Tornados, Breakfast Bacon, Egg and Cheese, 3 oz., (24 count)',24),
    ('Nature Valley Biscuits, 13.5 oz, 10 Count',10),
    ('Suave Shampoo, 12.6 oz, 2 count',2),
    ('(4 Pack) Fruit Refreshers, 7 oz Cup, 2 Count Box',4),
])
def test_ambiguous_count_size_cannot_be_claimed_as_total(title,units):
    source=package_metadata(title)
    assert source['packageUnits']==units and source['reportedSize']
    assert 'packageGrams' not in source and 'packageMilliliters' not in source

@pytest.mark.parametrize('title,ml', [
    ('Shampoo, 100 ml each, 2 count',200),
    ('Shampoo, 100 ml total, 2 count',100),
    ('Shampoo, 100 ml (Pack of 2)',200),
])
def test_explicit_package_capacity_is_preserved(title,ml):
    assert package_metadata(title)['packageMilliliters']==ml

def test_complete_long_catalog_prefix_produces_the_visible_listing(chat):
    text='1 package of 6 PACK G9 to E26/E27 Adapter G9 Plug-in Base to E26/27 Edition Screw Base Socket Converter Fits Halogen/LED/CFL Light Bulbs Heat-resistant Hazard-Free Over Burning'
    task=start(chat,text)
    assert task['status']=='awaiting_approval'
    assert task['offers'][0]['totalCents']==1099 and task['offers'][0]['quantity']==1
    assert task['offers'][0]['name'].startswith('6 PACK G9 to E26/E27 Adapter')
