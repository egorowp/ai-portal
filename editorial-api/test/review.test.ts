import assert from 'node:assert/strict';
import { test } from 'node:test';
import { addEvent, applyEditableFields, rejectReason } from '../src/review';
import type { Article } from '../src/types';

const actor = { login: 'anna', name: 'Анна' };
const article = (): Article => ({ id: '1', slug: 'a', title: 'T', url: 'https://example.com', status: 'review' });
const input = { title: ' New ', summary: ' S ', tags: ['AI', 'AI', ' LLM '], content: { kids: 'k', general: 'g', pro: 'p' } };

test('rejectReason accepts known reasons and requires a comment for "other"', () => {
  assert.equal(rejectReason('personal', ''), 'personal');
  assert.equal(rejectReason(undefined, 'free text'), undefined);
  assert.throws(() => rejectReason(undefined, ''), /rejection reason/);
  assert.throws(() => rejectReason('other', ''), /other/);
  assert.throws(() => rejectReason('nonsense', 'x'), /Unknown/);
});

test('applyEditableFields trims fields and removes duplicate tags', () => {
  const result = applyEditableFields(article(), input);
  assert.equal(result.title, 'New');
  assert.equal(result.summary, 'S');
  assert.deepEqual(result.tags, ['AI', 'LLM']);
  assert.deepEqual(result.content, { kids: 'k', general: 'g', pro: 'p' });
});

test('applyEditableFields rejects empty content and oversized titles', () => {
  assert.throws(() => applyEditableFields(article(), { ...input, content: { ...input.content, pro: ' ' } }), /content.pro/);
  assert.throws(() => applyEditableFields(article(), { ...input, title: 'x'.repeat(241) }), /Title/);
  assert.throws(() => applyEditableFields(article(), null), /Invalid request body/);
});

test('addEvent records the decision, reason and status', () => {
  const item = article();
  addEvent(item, 'reject', 'rejected', actor, 'Курсовая', 'personal');
  assert.equal(item.status, 'rejected');
  assert.equal(item.review?.decision, 'reject');
  assert.equal(item.review?.reject_reason, 'personal');
  assert.equal(item.review?.reviewed_by, 'anna');
  const [event] = item.review!.history!;
  assert.equal(event.reason, 'personal');
  assert.equal(event.actor_name, 'Анна');
});

test('history keeps the last 100 events', () => {
  const item = article();
  for (let i = 0; i < 105; i++) addEvent(item, 'edited', 'review', actor, `edit ${i}`);
  assert.equal(item.review!.history!.length, 100);
  assert.equal(item.review!.history![99].comment, 'edit 104');
});
