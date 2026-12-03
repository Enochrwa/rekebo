const mockStore = new Map<string, string>();
jest.mock('expo-secure-store', () => ({
  getItemAsync: jest.fn(async (k: string) => mockStore.get(k) ?? null),
  setItemAsync: jest.fn(async (k: string, v: string) => void mockStore.set(k, v)),
  deleteItemAsync: jest.fn(async (k: string) => void mockStore.delete(k)),
}));
import { secureTokenStorage } from '../src/lib/api';

test('the refresh token round-trips through SecureStore only', async () => {
  expect(await secureTokenStorage.get()).toBeNull();
  await secureTokenStorage.set('rk1_abc');
  expect(await secureTokenStorage.get()).toBe('rk1_abc');
  expect([...mockStore.keys()]).toEqual(['rekebo.refresh_token']);
  await secureTokenStorage.clear();
  expect(await secureTokenStorage.get()).toBeNull();
});
