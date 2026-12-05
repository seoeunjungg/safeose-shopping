import assert from 'node:assert/strict';
import {test} from 'node:test';
import {catalogRequest} from '../src/catalogRequest.ts';

test('long real listing keeps complete search words', () => {
  const title = '6 PACK G9 to E26/E27 Adapter, G9 Plug-in Base to E26/27 Edition Screw Base Socket Converter, Fits Halogen/LED/CFL Light Bulbs, Heat-resistant, Hazard-Free, Over Burning Protection';
  const request = catalogRequest(title);
  assert.ok(request.endsWith('Over Burning'));
  assert.ok(request.slice('1 package of '.length).length <= 170);
  for (const word of request.slice('1 package of '.length).split(' ')) assert.ok(title.includes(word));
});
test('short names preserve brand conjunctions and remove list separators', () => {
  assert.equal(catalogRequest('Head and Shoulders Shampoo, 12 fl oz'), '1 package of Head and Shoulders Shampoo 12 fl oz');
});
