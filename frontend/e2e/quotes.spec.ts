import { expect, test, type Browser, type Page } from '@playwright/test';
import { API } from '../playwright.config';

/** S5-07: a guest asks for a repair, three shops quote, the guest compares and approves one. */

const CODE = '123456';
const OTP_COOLDOWN_MS = 31_000;
// Unique per run, so a reused database never collides.
const run = Date.now() % 1_000_000;
const phone = (n: number) => `+25078${String(run).padStart(6, '0')}${n}`;

type Shop = { page: Page; id: string; name: string; price: number };

/** An owner with a live shop. Signing in as a web client leaves the session cookie in the browser. */
async function openShop(browser: Browser, n: number, price: number): Promise<Shop> {
  const context = await browser.newContext({ locale: 'en-US', permissions: ['clipboard-read', 'clipboard-write'] });
  const api = context.request;
  const web = { 'X-Client': 'web/1.0.0' };

  const asked = await api.post(`${API}/v1/auth/otp/request`, { data: { phone: phone(n) }, headers: web });
  expect(asked.status(), await asked.text()).toBe(202);
  const signedIn = await api.post(`${API}/v1/auth/otp/verify`, {
    headers: web,
    data: { phone: phone(n), code: CODE, age_confirmed: true, consents: [{ purpose: 'terms', version: 1 }, { purpose: 'privacy', version: 1 }] },
  });
  expect(signedIn.ok(), await signedIn.text()).toBe(true);
  const auth = { ...web, Authorization: `Bearer ${(await signedIn.json()).access_token}` };

  const areas: { id: string; code: string }[] = await (await api.get(`${API}/v1/admin-areas?level=district&lang=en`)).json();
  const categories: { id: string; slug: string; children?: unknown }[] = await (await api.get(`${API}/v1/public/request-options?lang=en`)).json();
  const district = areas.find((a) => a.code.endsWith('RUBAVU'));
  const smartphones = categories.find((c) => c.slug === 'smartphones');
  expect(district && smartphones).toBeTruthy();

  const name = `E2E Repair ${run}-${n}`;
  const created = await api.post(`${API}/v1/businesses`, {
    headers: auth,
    data: {
      name, slug: `e2e-${run}-${n}`, lang: 'en', admin_area_id: district!.id, category_ids: [smartphones!.id],
      contact_phone: phone(n), location: { lat: -1.7 - n / 1000, lng: 29.26 },
    },
  });
  expect(created.status(), await created.text()).toBe(201);
  return { page: await context.newPage(), id: (await created.json()).id, name, price };
}

async function sendRequest(page: Page, customer: string): Promise<void> {
  await page.goto('/request');
  await page.getByLabel('Device').selectOption({ label: 'Smartphones' });
  await page.getByRole('button', { name: 'Broken screen' }).click();
  await page.getByLabel('Describe the problem').fill('My phone screen is cracked and the touch is dead');
  await page.getByLabel('District').selectOption({ label: 'Rubavu' });
  await page.getByLabel(/I am 18 or older/).check();
  await page.getByLabel('Your phone number').fill(customer);
  await page.getByRole('button', { name: 'Send me a code' }).click();
  await page.getByLabel('6-digit code').fill(CODE);
  await page.getByRole('button', { name: 'Send request' }).click();
  await page.waitForURL(/\/track\//);
}

async function sendQuote(shop: Shop, requestId: string): Promise<void> {
  const { page } = shop;
  await page.goto(`/shop/${shop.id}/requests/${requestId}/quote`);
  const lines = page.getByTestId('quote-line');
  await lines.nth(0).getByLabel('What', { exact: true }).fill('Labour: fit the screen');
  await lines.nth(0).getByLabel('Price each (RWF)').fill('5000');
  await page.getByRole('button', { name: 'Add a line' }).click();
  await lines.nth(1).getByLabel('What', { exact: true }).fill('Replacement screen');
  await lines.nth(1).getByLabel('Part quality').selectOption('oem');
  await lines.nth(1).getByLabel('Price each (RWF)').fill(String(shop.price));
  // Save first: covers the draft ETag travelling across origins to the send call.
  await page.getByRole('button', { name: 'Save draft' }).click();
  await expect(page.getByText('Draft saved')).toBeVisible();
  await page.getByRole('button', { name: 'Send quote' }).click();
  await page.getByRole('button', { name: 'Send quote' }).click();
  await page.waitForURL(/\/quotes\/[0-9a-f-]{36}$/);
}

test('request → three quotes → approve', async ({ browser, page }) => {
  const shops = [await openShop(browser, 1, 30_000), await openShop(browser, 2, 20_000), await openShop(browser, 3, 45_000)] as const;
  const customer = phone(9);

  await sendRequest(page, customer);
  const codeSentAt = Date.now();
  const trackUrl = page.url();
  const token = trackUrl.split('/track/')[1]!;
  const tracked = await page.request.get(`${API}/v1/public/requests/track/${token}`);
  const requestId: string = (await tracked.json()).id;

  // Fan-out runs in the background worker; the tracking page polls and lists each shop it reached.
  await expect(page.getByText(shops[2].name)).toBeVisible({ timeout: 60_000 });
  // Signed-in pages are opened once and never reloaded mid-load: cutting off the session refresh
  // would lose the rotated cookie and sign the shop out.
  await shops[2].page.goto(`/shop/${shops[2].id}/requests`);
  await expect(shops[2].page.getByText('My phone screen is cracked').first()).toBeVisible();

  for (const shop of shops) await sendQuote(shop, requestId);

  await page.reload();
  const cards = page.getByTestId('quote-card').filter({ hasText: `E2E Repair ${run}-` });
  await expect(cards).toHaveCount(3);
  const cheapest = cards.filter({ hasText: shops[1].name });
  await expect(cheapest.getByText('Lowest price')).toBeVisible();
  await expect(cheapest.getByText('25,000 RWF')).toBeVisible();

  // The same phone asked for a code a moment ago; the server refuses another one too soon.
  await page.waitForTimeout(Math.max(0, OTP_COOLDOWN_MS - (Date.now() - codeSentAt)));
  await cheapest.getByRole('button', { name: 'Approve this quote' }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByLabel('Your phone number').fill(customer);
  await dialog.getByRole('button', { name: 'Send code' }).click();
  await dialog.getByLabel('Code', { exact: true }).fill(CODE);
  await dialog.getByRole('button', { name: 'Confirm and approve' }).click();

  await expect(cheapest.getByText('You approved this quote')).toBeVisible();
  await expect(cheapest.getByText(/Proof of what you approved: [0-9a-f]{16}/)).toBeVisible();
  await expect(cards.filter({ hasText: 'Not chosen' })).toHaveCount(2);
  await expect(page.getByRole('button', { name: 'Approve this quote' })).toHaveCount(0);

  // The chosen shop sees the outcome.
  await shops[1].page.reload();
  await expect(shops[1].page.getByText('Approved', { exact: true })).toBeVisible();
});

test('walk-in: the shop writes the quote, the customer approves on their own phone', async ({ browser }) => {
  const shop = await openShop(browser, 4, 18_000);
  const customer = phone(8);
  const { page } = shop;

  await page.goto(`/shop/${shop.id}/walk-in`);
  await page.getByLabel('Customer phone').fill(customer);
  await page.getByRole('combobox').first().selectOption({ label: 'Smartphones' }); // the Device select
  await page.getByLabel('What is wrong with the device?').fill('Customer at the counter: charging port is loose');
  const line = page.getByTestId('quote-line').first();
  await line.getByLabel('What', { exact: true }).fill('Replace charging port');
  await line.getByLabel('Price each (RWF)').fill(String(shop.price));
  await page.getByRole('button', { name: /Create and send quote/ }).click();

  await expect(page.getByRole('heading', { name: 'Show this to the customer' })).toBeVisible();
  await expect(page.getByRole('img', { name: 'Show this to the customer' })).toBeVisible();
  await page.getByRole('button', { name: 'Copy link' }).click();
  const link = await page.evaluate(() => navigator.clipboard.readText());
  expect(link).toMatch(/\/track\/[\w-]+$/);

  // Nothing was messaged to the customer: they arrive by the link and prove the phone themselves.
  const mine = await browser.newContext({ locale: 'en-US' });
  const phoneScreen = await mine.newPage();
  await phoneScreen.goto(new URL(new URL(link).pathname, 'http://localhost:3000').toString());
  const card = phoneScreen.getByTestId('quote-card');
  await expect(card).toContainText(shop.name);
  await expect(card).toContainText('18,000 RWF');
  await card.getByRole('button', { name: 'Approve this quote' }).click();
  const dialog = phoneScreen.getByRole('dialog');
  await dialog.getByLabel('Your phone number').fill(customer);
  await dialog.getByRole('button', { name: 'Send code' }).click();
  await dialog.getByLabel('Code', { exact: true }).fill(CODE);
  await dialog.getByRole('button', { name: 'Confirm and approve' }).click();
  await expect(card.getByText('You approved this quote')).toBeVisible();

  await page.goto(`/shop/${shop.id}/quotes`);
  await expect(page.getByText('Approved', { exact: true }).first()).toBeVisible();
});
