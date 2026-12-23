import assert from 'node:assert/strict';
import { test } from 'node:test';
import { MAX_PRICE_LIST_ROWS, parsePriceList } from './price-list.ts';

test('reads comma, semicolon and spreadsheet (tab) lists', () => {
  for (const sep of [',', ';', '\t']) {
    const out = parsePriceList(['A14 screen', '18000', '4', 'genuine', 'A14', 'Samsung'].join(sep), 'oem');
    assert.deepEqual(out.errors, []);
    assert.deepEqual(out.rows, [{ title: 'A14 screen', price: 18000, stock_qty: 4, part_grade: 'genuine', sku: 'A14', brand: 'Samsung' }]);
  }
});

test('skips a header and blank lines, uses the default grade, keeps quoted commas', () => {
  const out = parsePriceList('name,price,stock\n\n"Screen, black","18,000",2\n', 'used');
  assert.deepEqual(out.errors, []);
  assert.equal(out.rows[0]?.title, 'Screen, black');
  assert.equal(out.rows[0]?.price, 18000);
  assert.equal(out.rows[0]?.part_grade, 'used');
});

test('reports the line of each bad row instead of guessing', () => {
  const out = parsePriceList(['ok part;100;1', 'x;100;1', 'good;12.5;1', 'good;100;-1', 'good;100;1;shiny', 'only two;100', 'a part;100;1;;S1', 'b part;100;1;;s1'].join('\n'), 'oem');
  assert.deepEqual(out.errors.map((e) => [e.line, e.problem]), [[2, 'title'], [3, 'price'], [4, 'stock'], [5, 'grade'], [6, 'columns'], [8, 'sku']]);
  assert.equal(out.rows.length, 2);
});

test('stops at the server limit', () => {
  const out = parsePriceList(Array.from({ length: MAX_PRICE_LIST_ROWS + 1 }, (_, i) => `part ${i};100;1`).join('\n'), 'oem');
  assert.equal(out.rows.length, MAX_PRICE_LIST_ROWS);
  assert.deepEqual(out.errors, [{ line: MAX_PRICE_LIST_ROWS + 1, problem: 'tooMany' }]);
});
