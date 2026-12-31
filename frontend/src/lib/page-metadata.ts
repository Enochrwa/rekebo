import type { Metadata } from 'next';
import { headers } from 'next/headers';

import { siteUrl } from './env';
import { alternatesFor, LOCALE_HEADER, type LocalisedPath } from './locale-routes';

export async function localisedMetadata(path: LocalisedPath): Promise<Metadata> {
  const current = (await headers()).get(LOCALE_HEADER);
  return { alternates: alternatesFor(siteUrl(), path, current) };
}
