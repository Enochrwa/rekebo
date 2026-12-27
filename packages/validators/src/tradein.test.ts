import assert from 'node:assert/strict';
import { test } from 'node:test';
import { ownerStep } from './tradein.ts';

const offer = (status: 'offered' | 'accepted' | 'declined', revised_amount: number | null = null) => ({ status, revised_amount });

test('the next step follows the trade-in', () => {
  assert.equal(ownerStep({ status: 'open', offers: [] }), 'waiting');
  assert.equal(ownerStep({ status: 'open', offers: [offer('offered')] }), 'choose');
  assert.equal(ownerStep({ status: 'accepted', offers: [offer('accepted'), offer('declined')] }), 'handover');
  assert.equal(ownerStep({ status: 'accepted', offers: [offer('accepted', 45_000)] }), 'revision');
  assert.equal(ownerStep({ status: 'completed', offers: [offer('accepted')] }), 'completed');
  assert.equal(ownerStep({ status: 'expired', offers: [] }), 'closed');
});
