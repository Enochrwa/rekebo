'use client';

import type { components } from '@rekebo/api-client';
import { useState, type CSSProperties } from 'react';

type Photo = components['schemas']['StoryPhotoOut'];

/** Unpick to compare: the seam between before and after can be dragged, by touch or arrow keys. */
export function Compare({ before, after, labels, hint }: { before: Photo; after: Photo; labels: [string, string]; hint: string }) {
  const [at, setAt] = useState(50);
  return (
    <div className="rk-unpick" style={{ '--at': `${at}%` } as CSSProperties}>
      <figure className="after">
        <img src={after.url} width={after.width} height={after.height} alt={labels[1]} />
        <figcaption>{labels[1]}</figcaption>
      </figure>
      <figure className="before">
        <img src={before.url} width={before.width} height={before.height} alt={labels[0]} />
        <figcaption>{labels[0]}</figcaption>
      </figure>
      <span className="seam" aria-hidden="true" />
      <input type="range" min={0} max={100} step={5} value={at} aria-label={hint} onChange={(e) => setAt(Number(e.target.value))} />
    </div>
  );
}
