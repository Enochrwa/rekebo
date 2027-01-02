import type { components } from '@rekebo/api-client';

type Photo = components['schemas']['StoryPhotoOut'];

/** Before and after, side by side. No hooks: the no-JavaScript shop page uses it too. */
export function Pair({ before, after, labels }: { before: Photo; after: Photo; labels: [string, string] }) {
  return (
    <div className="rk-pair">
      {[before, after].map((p, i) => (
        <figure key={p.url}>
          <img src={p.url} width={p.width} height={p.height} alt={labels[i]} loading="lazy" />
          <figcaption>{labels[i]}</figcaption>
        </figure>
      ))}
    </div>
  );
}
