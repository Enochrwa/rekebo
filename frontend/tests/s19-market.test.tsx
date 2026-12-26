import { messages } from '@rekebo/i18n';
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import { NextIntlClientProvider } from 'next-intl';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { SellDesk } from '@/features/market/sell';
import { GradePair, type Listing } from '@/features/market/common';
import { fakeManager, ok, renderWith } from './helpers';

afterEach(cleanup);

const checks = { powers_on: true, screen: 'flawless', body: 'light_marks', battery: 'good', functions: 'all_work' };
const pair = (inspected: Listing['inspected']) =>
  render(
    <NextIntlClientProvider locale="en" messages={messages.en}>
      <GradePair listing={{ declared: { grade: 'b', truth_label: 'reported', checks } as Listing['declared'], inspected }} />
    </NextIntlClientProvider>,
  );

describe('the two grades', () => {
  it('says plainly when nobody inspected', () => {
    pair(null);
    expect(screen.getByText('Not inspected')).toBeTruthy();
    expect(screen.getByLabelText('Grade B')).toBeTruthy();
  });

  it('keeps the seller claim beside a different inspection result', () => {
    pair({ grade: 'c', truth_label: 'inspected', checks, inspected_at: '2026-12-26T10:00:00Z' } as Listing['inspected']);
    expect(screen.getByLabelText('Grade B')).toBeTruthy();
    expect(screen.getByLabelText('Grade C')).toBeTruthy();
  });
});

describe('the selling desk', () => {
  it('invites a shop with nothing listed to add a device', async () => {
    const manager = fakeManager({}, { status: 'authenticated' });
    manager.client.GET.mockImplementation(async (path: string) =>
      path === '/v1/businesses/{business_id}'
        ? ok({ my_role: 'owner', verification_tier: 'basic' })
        : ok({ items: [], next_cursor: null }),
    );
    renderWith(<SellDesk businessId="b1" />, manager);
    await waitFor(() => expect(screen.getByText('No devices listed yet.')).toBeTruthy());
    expect(vi.mocked(manager.client.GET)).toHaveBeenCalled();
  });
});
