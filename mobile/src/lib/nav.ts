import type { Href, useRouter } from 'expo-router';

type Router = ReturnType<typeof useRouter>;

/** Routes are plain strings here; typed-route generation (.expo/types) is not available in CI. */
export const push = (router: Router, path: string): void => router.push(path as Href);
export const replace = (router: Router, path: string): void => router.replace(path as Href);
