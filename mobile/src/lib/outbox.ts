import { ApiError, NetworkError } from '@rekebo/api-client';

/**
 * Things the person did while offline (or on a bad connection) that still have to reach the server.
 * One SQLite row each. Replay always reuses the row's idempotency key, so a request that did reach the
 * server before the connection dropped is never created twice.
 */
export type OutboxStatus = 'pending' | 'sending' | 'failed' | 'done';

export interface OutboxItem {
  id: string;
  kind: string;
  payload: Record<string, unknown>;
  idempotencyKey: string;
  attempts: number;
  nextAttemptAt: number;
  status: OutboxStatus;
  createdAt: number;
  /** Error class or problem code only: never a message that could echo what the person wrote. */
  lastError: string | null;
}

/** The slice of `expo-sqlite`'s database the outbox needs (and what tests fake). */
export interface OutboxDb {
  execAsync(sql: string): Promise<void>;
  runAsync(sql: string, params: (string | number | null)[]): Promise<unknown>;
  getAllAsync<T>(sql: string, params: (string | number | null)[]): Promise<T[]>;
}

export interface HandlerContext {
  key: string;
  /** Persist progress (e.g. photos already uploaded) so a replay resumes instead of starting over. */
  save(payload: Record<string, unknown>): Promise<void>;
}
export type Handler = (payload: Record<string, unknown>, ctx: HandlerContext) => Promise<void>;

export interface OutboxOptions {
  db: OutboxDb;
  handlers: Record<string, Handler>;
  now?: () => number;
  online?: () => Promise<boolean>;
  newId?: () => string;
  maxAttempts?: number;
}

const TABLE = `CREATE TABLE IF NOT EXISTS outbox (
  id TEXT PRIMARY KEY NOT NULL,
  kind TEXT NOT NULL,
  payload TEXT NOT NULL,
  idempotency_key TEXT NOT NULL,
  attempts INTEGER NOT NULL DEFAULT 0,
  next_attempt_at INTEGER NOT NULL,
  status TEXT NOT NULL,
  created_at INTEGER NOT NULL,
  last_error TEXT
)`;

interface Row {
  id: string; kind: string; payload: string; idempotency_key: string; attempts: number;
  next_attempt_at: number; status: OutboxStatus; created_at: number; last_error: string | null;
}

const FIRST_DELAY_MS = 5_000;
const MAX_DELAY_MS = 30 * 60_000;
/** Seconds-scale doubling: 5 s, 10 s, 20 s … capped at 30 minutes. */
export const backoffMs = (attempts: number): number => Math.min(FIRST_DELAY_MS * 2 ** Math.max(0, attempts - 1), MAX_DELAY_MS);

/** Worth trying again: no connection, server trouble, rate limit, or the first attempt still running. */
export function isTransient(e: unknown): boolean {
  if (e instanceof NetworkError) return true;
  if (e instanceof ApiError) return e.status >= 500 || e.status === 429 || e.status === 408 || e.code === 'idempotency.in_progress';
  return false;
}

export const errorTag = (e: unknown): string => (e instanceof ApiError ? e.code : e instanceof Error ? e.name : 'unknown');

const randomId = (): string => `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;

function toItem(r: Row): OutboxItem {
  return {
    id: r.id, kind: r.kind, payload: JSON.parse(r.payload) as Record<string, unknown>, idempotencyKey: r.idempotency_key,
    attempts: r.attempts, nextAttemptAt: r.next_attempt_at, status: r.status, createdAt: r.created_at, lastError: r.last_error,
  };
}

export class Outbox {
  private readonly db: OutboxDb;
  private readonly handlers: Record<string, Handler>;
  private readonly now: () => number;
  private readonly online: () => Promise<boolean>;
  private readonly newId: () => string;
  private readonly maxAttempts: number;
  private readonly listeners = new Set<() => void>();
  private running: Promise<void> | null = null;

  constructor(o: OutboxOptions) {
    this.db = o.db;
    this.handlers = o.handlers;
    this.now = o.now ?? Date.now;
    this.online = o.online ?? (async () => true);
    this.newId = o.newId ?? randomId;
    this.maxAttempts = o.maxAttempts ?? 8;
  }

  /** Creates the table; a row left "sending" by a killed app goes back to waiting. */
  async init(): Promise<void> {
    await this.db.execAsync(TABLE);
    await this.db.runAsync("UPDATE outbox SET status = 'pending' WHERE status = 'sending'", []);
    await this.db.runAsync("DELETE FROM outbox WHERE status = 'done'", []);
    this.emit();
  }

  subscribe(fn: () => void): () => void {
    this.listeners.add(fn);
    return () => { this.listeners.delete(fn); };
  }

  private emit(): void {
    this.listeners.forEach((l) => l());
  }

  async enqueue(kind: string, payload: Record<string, unknown>, key?: string): Promise<OutboxItem> {
    const id = this.newId();
    const at = this.now();
    const idempotencyKey = key ?? `${id}-k`;
    await this.db.runAsync(
      'INSERT INTO outbox (id, kind, payload, idempotency_key, attempts, next_attempt_at, status, created_at, last_error) VALUES (?, ?, ?, ?, 0, ?, ?, ?, NULL)',
      [id, kind, JSON.stringify(payload), idempotencyKey, at, 'pending', at],
    );
    this.emit();
    return { id, kind, payload, idempotencyKey, attempts: 0, nextAttemptAt: at, status: 'pending', createdAt: at, lastError: null };
  }

  /** Everything the person still has to know about: waiting, running or given up on. */
  async list(): Promise<OutboxItem[]> {
    const rows = await this.db.getAllAsync<Row>("SELECT * FROM outbox WHERE status != 'done' ORDER BY created_at, id", []);
    return rows.map(toItem);
  }

  async count(): Promise<number> {
    return (await this.list()).length;
  }

  async discard(id: string): Promise<void> {
    await this.db.runAsync('DELETE FROM outbox WHERE id = ?', [id]);
    this.emit();
  }

  /** Manual retry of an item that was given up on (or is waiting out its backoff). */
  async retry(id: string): Promise<void> {
    await this.db.runAsync("UPDATE outbox SET status = 'pending', attempts = 0, next_attempt_at = ?, last_error = NULL WHERE id = ?", [this.now(), id]);
    this.emit();
    await this.flush();
  }

  /** Runs everything that is due, oldest first, one at a time. Safe to call from anywhere, any number of times. */
  flush(): Promise<void> {
    if (!this.running) {
      this.running = this.drain().finally(() => { this.running = null; });
    }
    return this.running;
  }

  private async drain(): Promise<void> {
    if (!(await this.online())) return; // waiting for a connection is not a failed attempt
    for (;;) {
      const due = await this.db.getAllAsync<Row>(
        "SELECT * FROM outbox WHERE status = 'pending' AND next_attempt_at <= ? ORDER BY created_at, id LIMIT 1",
        [this.now()],
      );
      const row = due[0];
      if (!row) return;
      await this.run(toItem(row));
    }
  }

  private async run(item: OutboxItem): Promise<void> {
    const handler = this.handlers[item.kind];
    await this.db.runAsync("UPDATE outbox SET status = 'sending' WHERE id = ?", [item.id]);
    this.emit();
    if (!handler) {
      await this.db.runAsync("UPDATE outbox SET status = 'failed', last_error = 'no_handler' WHERE id = ?", [item.id]);
      this.emit();
      return;
    }
    try {
      await handler(item.payload, {
        key: item.idempotencyKey,
        save: async (next) => { await this.db.runAsync('UPDATE outbox SET payload = ? WHERE id = ?', [JSON.stringify(next), item.id]); },
      });
      await this.db.runAsync('DELETE FROM outbox WHERE id = ?', [item.id]);
    } catch (e) {
      const attempts = item.attempts + 1;
      if (isTransient(e) && attempts < this.maxAttempts) {
        await this.db.runAsync(
          "UPDATE outbox SET status = 'pending', attempts = ?, next_attempt_at = ?, last_error = ? WHERE id = ?",
          [attempts, this.now() + backoffMs(attempts), errorTag(e), item.id],
        );
      } else {
        await this.db.runAsync("UPDATE outbox SET status = 'failed', attempts = ?, last_error = ? WHERE id = ?", [attempts, errorTag(e), item.id]);
      }
    }
    this.emit();
  }
}
