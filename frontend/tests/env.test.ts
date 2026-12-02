import { expect, test } from 'vitest';
import { apiBaseUrl } from '../src/lib/env';

test('apiBaseUrl prefers internal URL and trims trailing slash', () => {
  expect(apiBaseUrl({ API_INTERNAL_URL: 'http://api:8000/', NEXT_PUBLIC_API_URL: 'https://x' })).toBe('http://api:8000');
  expect(apiBaseUrl({})).toBe('http://localhost:8000');
});
