/**
 * `fetch` for calls the web server makes to the API while rendering a page. It gives up after five
 * seconds, and identifies this server so that the API does not count every visitor's page view
 * against one address (S25-05). Server-only: the token must never reach a browser bundle.
 */
export const serverFetch = ((request: Request) => {
  const token = process.env['INTERNAL_API_TOKEN'];
  if (token) request.headers.set('X-Internal-Token', token);
  return fetch(request, { signal: AbortSignal.timeout(5000) });
}) as typeof fetch;
