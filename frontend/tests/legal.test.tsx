import { screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { LegalPage } from '@/features/legal/legal-page';
import { fakeManager, renderWith } from './helpers';

describe('public legal pages', () => {
  it.each([['privacy', 'Privacy notice', 'Who we are'], ['terms', 'Terms of use', 'What Rekebo is']] as const)(
    '%s renders every section and the draft notice until reviewed', async (doc, title, first) => {
      renderWith(<LegalPage doc={doc} />, fakeManager());
      expect(await screen.findByRole('heading', { level: 1, name: title })).toBeInTheDocument();
      expect(screen.getByRole('heading', { name: first })).toBeInTheDocument();
      expect(screen.getAllByRole('heading', { level: 2 }).length).toBeGreaterThanOrEqual(10);
      expect(screen.getByText(/Draft text/)).toBeInTheDocument();
      expect(screen.getByText(/privacy@rekebo.com/)).toBeInTheDocument();
    },
  );
});
