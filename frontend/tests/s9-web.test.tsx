import { messages } from '@rekebo/i18n';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { createElement } from 'react';
import { NextIntlClientProvider } from 'next-intl';
import { describe, expect, it } from 'vitest';
import { AdminGate, percent, secondsToHours, secondsToMinutes } from '@/features/admin/gate';
import { GetApp, isAndroidPhone } from '@/features/auth/get-app';
import { PhonesPanel } from '@/features/notifications/phones';
import { Endorsements, normaliseCode, validCode } from '@/features/shop/endorsements';
import { ANDROID_PACKAGE, assetLinks, parseFingerprints } from '@/lib/assetlinks';
import { GET } from '@/app/.well-known/assetlinks.json/route';
import { fakeManager, ok, renderWith } from './helpers';

const FP = Array.from({ length: 32 }, (_, i) => i.toString(16).padStart(2, '0').toUpperCase()).join(':');

describe('assetlinks', () => {
  it('states nothing without fingerprints, never a made-up one', () => {
    expect(assetLinks(undefined)).toEqual([]);
    expect(assetLinks('not-a-fingerprint, 12:34')).toEqual([]);
  });
  it('lists valid fingerprints for the app package, normalised to upper case', () => {
    expect(parseFingerprints(` ${FP.toLowerCase()} ,${FP}`)).toEqual([FP, FP]);
    const [s] = assetLinks(FP);
    expect(s.target).toEqual({ namespace: 'android_app', package_name: ANDROID_PACKAGE, sha256_cert_fingerprints: [FP] });
    expect(s.relation).toEqual(['delegate_permission/common.handle_all_urls']);
  });
  it('is served as JSON with a short cache while unconfigured', async () => {
    const res = GET();
    expect(res.headers.get('content-type')).toContain('application/json');
    expect(res.headers.get('cache-control')).toContain('max-age=60');
    expect(await res.json()).toEqual([]);
  });
});

describe('Get the app', () => {
  it('only shows on Android phones when the listing is configured', () => {
    expect(isAndroidPhone('Mozilla/5.0 (Linux; Android 13; Tecno) Mobile Safari')).toBe(true);
    expect(isAndroidPhone('Mozilla/5.0 (X11; Linux x86_64)')).toBe(false);
    const shown = (props: { url?: string; userAgent?: string }) => {
      cleanup();
      const { container } = render(
        createElement(NextIntlClientProvider, { locale: 'en', messages: messages.en }, createElement(GetApp, props)),
      );
      return container.innerHTML;
    };
    expect(shown({ url: undefined, userAgent: 'Android Mobile' })).toBe('');
    expect(shown({ url: 'https://play.google.com/x', userAgent: 'Windows' })).toBe('');
    expect(shown({ url: 'https://play.google.com/x', userAgent: 'Android Mobile' })).toContain('href="https://play.google.com/x"');
    // The shop page asks shop staff to work from their phone, in its own words (S10).
    expect(shown({ url: 'https://play.google.com/x', userAgent: 'Android Mobile', variant: 'shop' } as never)).toContain(messages.en.home.getAppShop);
  });
});

describe('endorsements', () => {
  it('normalises and validates the passport code', () => {
    expect(normaliseCode(' abcd-2345 efgh ')).toBe('ABCD2345EFGH');
    expect(validCode('abcd2345')).toBe(true);
    expect(validCode('abc')).toBe(false);
  });

  it('lists, endorses and withdraws', async () => {
    const m = fakeManager();
    const rows = [{ id: 'e1', technician_code: 'ABCD2345EFGH', technician_name: 'Jean Claude', created_at: '2026-01-01T00:00:00Z' }];
    m.client.GET.mockResolvedValue(ok(rows));
    m.client.POST.mockResolvedValue(ok({ id: 'e2' }));
    m.client.DELETE.mockResolvedValue(ok(null, 204));
    renderWith(<Endorsements businessId="b1" />, m);
    expect(await screen.findByText('Jean Claude')).toBeTruthy();
    expect(screen.getByRole('link', { name: 'View passport' }).getAttribute('href')).toBe('/t/ABCD2345EFGH');
    const add = screen.getByRole('button', { name: 'Endorse' }) as HTMLButtonElement;
    expect(add.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText('Technician Passport code'), { target: { value: 'wxyz 6789 qrst' } });
    fireEvent.click(add);
    await waitFor(() => expect(m.client.POST).toHaveBeenCalledWith('/v1/businesses/{business_id}/technicians', expect.objectContaining({ body: { code: 'WXYZ6789QRST' } })));
    expect(await screen.findByText('Endorsed.')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Withdraw' }));
    await waitFor(() => expect(m.client.DELETE).toHaveBeenCalledWith('/v1/businesses/{business_id}/technicians/{endorsement_id}', { params: { path: { business_id: 'b1', endorsement_id: 'e1' } } }));
  });
});

describe('admin gate', () => {
  it('formats numbers honestly', () => {
    expect(percent(0.5)).toBe('50%');
    expect(percent(null)).toBeNull();
    expect(secondsToMinutes(3600)).toBe(60);
    expect(secondsToHours(5400)).toBe(1.5);
    expect(secondsToHours(undefined)).toBeNull();
  });

  it('shows each target as met or not, and a dash instead of a number it does not have', async () => {
    const m = fakeManager();
    m.client.GET.mockImplementation(async (path: string) => {
      if (path === '/v1/admin/metrics/gate') return ok({ weekly_active_shops: 31, quote_response_median_minutes: null, devices_registered: 120, service_events: 40, targets: { weekly_active_shops: 30, quote_response_median_minutes: 120, devices_registered: 500 }, met: { weekly_active_shops: true, quote_response_median_minutes: false, devices_registered: false } });
      if (path === '/v1/admin/metrics/pilot') return ok({ tickets: { created: 10, active: 3, with_evidence: 8, median_seconds_to_ready: 7200 }, evidence_coverage: 0.8, reviews: { reviews: 4, average_rating: 4.25 }, open_reports: 1 });
      return ok({ matched_requests: 20, requests_with_quote: 15, quotes_sent: 40, requests_with_three_or_more: 9, share_with_three_or_more: 0.6, acceptance_rate: null, median_first_quote_seconds: 1800, p90_first_quote_seconds: 6000, by_status: {}, since: '2026-01-01' });
    });
    renderWith(<AdminGate />, m);
    expect(await screen.findByText('31')).toBeTruthy();
    expect(screen.getByText(/Target met · Target: 30/)).toBeTruthy();
    expect(screen.getByText(/No data yet/)).toBeTruthy();
    expect(screen.getByText(/Not yet · Target: 500/)).toBeTruthy();
    expect(await screen.findByText('80%')).toBeTruthy();
    expect(screen.getByText('30 min')).toBeTruthy();
    expect(screen.getByText('2 h')).toBeTruthy();
    expect(screen.getByText(/Nothing on this page is estimated/)).toBeTruthy();
  });
});

describe('phones that get alerts', () => {
  it('lists phones without tokens and removes one', async () => {
    const m = fakeManager();
    const rows = [{ id: 'p1', platform: 'android', locale: 'en', created_at: '2026-12-01T00:00:00Z', last_seen_at: '2026-12-10T00:00:00Z' }];
    m.client.GET.mockResolvedValue(ok(rows));
    m.client.DELETE.mockResolvedValue(ok(null, 204));
    renderWith(<PhonesPanel />, m);
    expect(await screen.findByText('Android')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Remove this phone' }));
    await waitFor(() => expect(m.client.DELETE).toHaveBeenCalledWith('/v1/me/push-tokens/{token_id}', { params: { path: { token_id: 'p1' } } }));
  });

  it('says so when no phone is signed up', async () => {
    const m = fakeManager();
    m.client.GET.mockResolvedValue(ok([]));
    renderWith(<PhonesPanel />, m);
    expect(await screen.findByText(/No phone is signed up/)).toBeTruthy();
  });
});
