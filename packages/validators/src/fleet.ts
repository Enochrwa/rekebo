/**
 * An organisation's device list pasted or read from a spreadsheet (Fleet, S21). The first line may
 * name the columns (English, French or the template's own names); without one the order is
 * `FLEET_COLUMNS`. Tabs, semicolons and commas all work. Shared by web and mobile; the API
 * checks every row again.
 */
import { cells } from './price-list.ts';

export const FLEET_COLUMNS = ['category', 'brand', 'model', 'serial', 'imei', 'asset_tag', 'department', 'custodian', 'acquired_on', 'price'] as const;
export type FleetColumn = (typeof FLEET_COLUMNS)[number];
export type FleetRow = Record<FleetColumn, string>;

export const MAX_FLEET_ROWS = 500;
export const FLEET_TEMPLATE = `${FLEET_COLUMNS.join(',')}\nlaptops,HP,ProBook 450,5CD1234XYZ,,ICT-001,ICT lab,Room 3,2026-01-31,450000\n`;

const ALIASES: Record<string, FleetColumn> = {
  category: 'category', type: 'category', kind: 'category', categorie: 'category', 'type of device': 'category',
  brand: 'brand', make: 'brand', marque: 'brand',
  model: 'model', modele: 'model', 'model name': 'model',
  serial: 'serial', 'serial number': 'serial', 's/n': 'serial', sn: 'serial', 'numero de serie': 'serial',
  imei: 'imei',
  asset_tag: 'asset_tag', 'asset tag': 'asset_tag', tag: 'asset_tag', 'asset number': 'asset_tag', inventory: 'asset_tag', 'numero d inventaire': 'asset_tag',
  department: 'department', departement: 'department', service: 'department', location: 'department',
  custodian: 'custodian', 'assigned to': 'custodian', user: 'custodian', 'kept by': 'custodian', responsable: 'custodian',
  acquired_on: 'acquired_on', 'acquired on': 'acquired_on', 'purchase date': 'acquired_on', 'date bought': 'acquired_on', 'date d achat': 'acquired_on',
  price: 'price', cost: 'price', 'price rwf': 'price', price_rwf: 'price', prix: 'price',
};

const key = (value: string) =>
  value.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[’']/g, ' ').replace(/\s+/g, ' ').trim().toLowerCase();

export interface FleetSheet {
  rows: FleetRow[];
  /** Header names that were not understood; their columns are ignored. */
  ignored: string[];
  problem: 'empty' | 'noCategory' | 'tooMany' | null;
}

export function parseFleetSheet(text: string): FleetSheet {
  const lines = text.replace(/^\ufeff/, '').split(/\r?\n/).filter((l) => l.trim());
  const none: FleetSheet = { rows: [], ignored: [], problem: 'empty' };
  const first = lines[0];
  if (!first) return none;
  const separator = first.includes('\t') ? '\t' : first.includes(';') ? ';' : ',';
  const head = cells(first, separator);
  const named = head.map((h) => ALIASES[key(h)]);
  // A header names at least two known columns; a single match could be an ordinary value.
  const hasHeader = named.filter(Boolean).length >= 2;
  const columns: (FleetColumn | undefined)[] = hasHeader ? named : [...FLEET_COLUMNS];
  if (hasHeader && !columns.includes('category')) return { ...none, problem: 'noCategory' };
  const data = hasHeader ? lines.slice(1) : lines;
  if (!data.length) return none;
  if (data.length > MAX_FLEET_ROWS) return { ...none, problem: 'tooMany' };
  const rows = data.map((line) => {
    const values = cells(line, separator);
    const row = Object.fromEntries(FLEET_COLUMNS.map((c) => [c, ''])) as FleetRow;
    columns.forEach((column, i) => {
      // Spreadsheets quote text that looks like a formula with an apostrophe; drop it again.
      if (column) row[column] = (values[i] ?? '').replace(/^'(?=[=+\-@])/, '').slice(0, 200);
    });
    return row;
  });
  return { rows, ignored: hasHeader ? head.filter((h, i) => h && !named[i]) : [], problem: null };
}
