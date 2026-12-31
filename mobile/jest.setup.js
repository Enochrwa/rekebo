/* global jest, afterAll */
/* React Query keeps finished queries and mutations for five minutes on a timer. In tests that
 * timer kept Jest alive after the last assertion (S25-08). Every client made by a test file is
 * cleared once its tests, and their unmounts, are done. */
const mockClients = new Set();

jest.mock('@tanstack/react-query', () => {
  const actual = jest.requireActual('@tanstack/react-query');
  class TrackedQueryClient extends actual.QueryClient {
    constructor(config) {
      super(config);
      mockClients.add(this);
    }
  }
  return { ...actual, QueryClient: TrackedQueryClient };
});

// Freshness and cleanup timers must never be what keeps the process alive.
const { timeoutManager } = jest.requireActual('@tanstack/react-query');
const unreffed = (timer) => {
  timer?.unref?.();
  return timer;
};
timeoutManager.setTimeoutProvider({
  setTimeout: (fn, ms) => unreffed(setTimeout(fn, ms)),
  clearTimeout: (id) => clearTimeout(id),
  setInterval: (fn, ms) => unreffed(setInterval(fn, ms)),
  clearInterval: (id) => clearInterval(id),
});

afterAll(() => {
  for (const client of mockClients) client.clear();
  mockClients.clear();
});
