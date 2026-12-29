/**
 * A supplier's pasted price list (Parts Radar, S14). One part per line:
 * `name, price, stock[, grade[, sku[, brand]]]`, separated by tabs, semicolons or commas
 * (a spreadsheet copy is tab-separated). Shared by web and mobile; the API validates again.
 */
export const PART_GRADES = ['genuine', 'oem', 'aftermarket_a', 'aftermarket_b', 'refurbished', 'used'] as const;
export type PartGradeCode = (typeof PART_GRADES)[number];

export const MAX_PRICE_LIST_ROWS = 100;

export interface PriceListRow {
  title: string;
  price: number;
  stock_qty: number;
  part_grade: PartGradeCode;
  sku: string | null;
  brand: string | null;
}

export type PriceListProblem = 'columns' | 'title' | 'price' | 'stock' | 'grade' | 'sku' | 'tooMany';

export interface PriceList {
  rows: PriceListRow[];
  errors: { line: number; problem: PriceListProblem }[];
}

/** Splits one line, honouring double quotes so `"Screen, black",18000,2` stays three columns. */
export function cells(line: string, separator: string): string[] {
  const out: string[] = [];
  let cell = '';
  let quoted = false;
  for (let i = 0; i < line.length; i++) {
    const c = line.charAt(i);
    if (c === '"') {
      if (quoted && line.charAt(i + 1) === '"') {
        cell += '"';
        i++;
      } else quoted = !quoted;
    } else if (c === separator && !quoted) {
      out.push(cell.trim());
      cell = '';
    } else cell += c;
  }
  out.push(cell.trim());
  return out;
}

/** Whole francs: "18000", "18 000" or "18.000". Anything with decimals is refused, not rounded. */
function whole(value: string): number | null {
  const v = value.replace(/\s/g, '').replace(/rwf$/i, '');
  if (/^\d+$/.test(v)) return Number(v);
  return /^\d{1,3}([.,]\d{3})+$/.test(v) ? Number(v.replace(/[.,]/g, '')) : null;
}

export function parsePriceList(text: string, defaultGrade: PartGradeCode): PriceList {
  const result: PriceList = { rows: [], errors: [] };
  const lines = text.split(/\r?\n/);
  const first = lines.find((l) => l.trim());
  if (!first) return result;
  const separator = first.includes('\t') ? '\t' : first.includes(';') ? ';' : ',';
  const skus = new Set<string>();
  let seen = 0;
  lines.forEach((raw, index) => {
    if (!raw.trim()) return;
    const line = index + 1;
    const [title = '', price = '', stock = '', grade = '', sku = '', brand = ''] = cells(raw, separator);
    // A header row has a word where the price belongs.
    if (seen++ === 0 && price && !/\d/.test(price)) return;
    const fail = (problem: PriceListProblem) => result.errors.push({ line, problem });
    if (cells(raw, separator).length < 3) return fail('columns');
    if (title.length < 3 || title.length > 120) return fail('title');
    const amount = whole(price);
    if (amount === null || amount < 1 || amount > 10_000_000) return fail('price');
    const qty = whole(stock);
    if (qty === null || qty > 100_000) return fail('stock');
    const code = (grade.toLowerCase().replace(/[\s-]/g, '_') || defaultGrade) as PartGradeCode;
    if (!PART_GRADES.includes(code)) return fail('grade');
    if (sku.length > 40 || (sku && skus.has(sku.toLowerCase()))) return fail('sku');
    if (sku) skus.add(sku.toLowerCase());
    if (result.rows.length >= MAX_PRICE_LIST_ROWS) return fail('tooMany');
    result.rows.push({ title, price: amount, stock_qty: qty, part_grade: code, sku: sku || null, brand: brand.slice(0, 60) || null });
  });
  return result;
}
