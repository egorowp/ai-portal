import assert from 'node:assert/strict';
import { test } from 'node:test';
import { MOVED_TOPICS, topicsOf } from '../src/data/topics.ts';

const labels = (...tags: unknown[]) => topicsOf(tags).map((topic) => topic.label);

test('spellings and languages of a tag give one topic', () => {
  assert.deepEqual(labels('Open Source', 'open-source', 'OpenSource'), ['Открытый код']);
  assert.deepEqual(labels('Machine Learning', 'машинное обучение', 'ML'), ['Машинное обучение']);
  assert.deepEqual(labels('image-text-to-text'), ['Мультимодальные модели']);
});

test('unknown tags become topics only in Russian', () => {
  assert.deepEqual(labels('muse_glimmer', 'AI', 'ИИ', '', null), []);
  assert.deepEqual(labels('квантовые вычисления'), ['Квантовые вычисления']);
});

test('old addresses lead to other, existing topics', () => {
  const slugs = new Set(topicsOf(['LLM', 'ML', 'open source', 'MCP', 'Rust', 'gguf', 'computer vision', 'VLM', 'GRPO', 'образование', 'космос', 'оптимизация']).map((topic) => topic.slug));
  for (const [from, to] of Object.entries(MOVED_TOPICS)) {
    assert.ok(slugs.has(to), to);
    assert.notEqual(from, to);
  }
});
