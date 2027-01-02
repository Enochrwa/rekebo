import { hillScene } from '@rekebo/design-tokens';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { Hills } from '../src/components/ui/hills';
import { Compare } from '../src/features/community/compare';

const photo = (name: string) => ({ url: `https://media.test/${name}.jpg`, width: 480, height: 640 });

describe('Ubudozi additions', () => {
  it('draws each shop its own stitched path, the same every time', () => {
    expect(hillScene('kimironko').trail).toEqual(hillScene('kimironko').trail);
    expect(hillScene('kimironko').trail).not.toEqual(hillScene('remera').trail);
    expect(renderToStaticMarkup(<Hills seed="kimironko" />)).toContain('class="trail"');
  });

  it('compares before and after with a named native slider', () => {
    const html = renderToStaticMarkup(<Compare before={photo('b')} after={photo('a')} labels={['Before', 'After']} hint="Drag to compare" />);
    expect(html).toContain('type="range"');
    expect(html).toContain('aria-label="Drag to compare"');
    expect(html).toContain('alt="Before"');
    expect(html).toContain('alt="After"');
  });
});
