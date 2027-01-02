import type { components } from '@rekebo/api-client';
import { Pair } from './pair';

type T = (key: string, values?: Record<string, string | number>) => string;
export type PublicStories = components['schemas']['StoryPage'];

/** Repair stories on the shop page, without JavaScript. Questions live on each story's page. */
export function PublicStoriesSection({ data, t, pixelBase }: { data: PublicStories; t: T; pixelBase?: string | undefined }) {
  if (!data.items.length) return null;
  return (
    <section aria-labelledby="stories-h" className="space-y-3 px-4 pt-6">
      <h2 id="stories-h" className="rk-section-title">{t('community.stories')}</h2>
      {data.items.map((s) => (
        <article key={s.id} className="rk-card space-y-2">
          <Pair before={s.before} after={s.after} labels={[t('community.before'), t('community.after')]} />
          <h3 className="font-semibold" lang={s.lang}>
            <a href={`/stories/${s.id}`} className="underline">{s.title}</a>
          </h3>
          {s.body ? <p className="whitespace-pre-wrap text-sm" lang={s.lang}>{s.body}</p> : null}
          {pixelBase ? <img src={`${pixelBase}/v1/public/views/story/${s.id}`} width={1} height={1} alt="" loading="lazy" /> : null}
        </article>
      ))}
    </section>
  );
}
