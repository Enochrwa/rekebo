import assert from 'node:assert/strict';
import test from 'node:test';
import { applyVoice, voiceCorrections, type VoiceFields } from './voice.ts';

const empty: VoiceFields = { categoryId: '', faultCode: '', districtId: '', description: '', urgency: 'this_week' };

test('fills only what was heard', () => {
  const out = applyVoice(empty, { category_id: 'c1', urgency: 'today' }, 'telefone yanjye');
  assert.deepEqual(out, { ...empty, categoryId: 'c1', urgency: 'today', description: 'telefone yanjye' });
});

test('keeps typed text and drops a fault that belonged to another device', () => {
  const typed = { ...empty, categoryId: 'old', faultCode: 'keyboard', description: 'my own words' };
  const out = applyVoice(typed, { category_id: 'new', urgency: 'whenever' }, 'heard');
  assert.equal(out.faultCode, '');
  assert.equal(out.description, 'my own words');
  assert.equal(out.urgency, 'this_week');
});

test('counts only heard fields that were changed', () => {
  const heard = { category_id: 'c1', district_id: 'd1' };
  assert.deepEqual(voiceCorrections({ ...empty, categoryId: 'c1', districtId: 'd2', faultCode: 'x' }, heard), ['district']);
});
