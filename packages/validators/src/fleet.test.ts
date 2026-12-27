import assert from 'node:assert/strict';
import { test } from 'node:test';
import { FLEET_TEMPLATE, MAX_FLEET_ROWS, parseFleetSheet } from './fleet.ts';

test('reads the template it offers', () => {
  const sheet = parseFleetSheet(FLEET_TEMPLATE);
  assert.equal(sheet.problem, null);
  assert.equal(sheet.rows.length, 1);
  assert.equal(sheet.rows[0]?.asset_tag, 'ICT-001');
  assert.equal(sheet.rows[0]?.price, '450000');
});

test('takes a French spreadsheet copy with accents, tabs and extra columns', () => {
  const sheet = parseFleetSheet('Catégorie\tMarque\tModèle\tNuméro de série\tRemarque\nlaptops\tDell\t"E54, 70"\tAB12\tok');
  assert.deepEqual(sheet.ignored, ['Remarque']);
  assert.equal(sheet.rows[0]?.model, 'E54, 70');
  assert.equal(sheet.rows[0]?.serial, 'AB12');
});

test('without a header the column order is the template order', () => {
  const sheet = parseFleetSheet('smartphones;Tecno;Spark;SN1');
  assert.equal(sheet.rows[0]?.category, 'smartphones');
  assert.equal(sheet.rows[0]?.serial, 'SN1');
});

test('says why nothing can be read', () => {
  assert.equal(parseFleetSheet('  \n').problem, 'empty');
  assert.equal(parseFleetSheet('brand,model\nHP,450').problem, 'noCategory');
  assert.equal(parseFleetSheet('category,brand\n'.concat('laptops,HP\n'.repeat(MAX_FLEET_ROWS + 1))).problem, 'tooMany');
});
