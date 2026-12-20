import type { Article, ReviewEvent } from './types';

/**
 * Rejection categories. The agent reads them from data/news to tune source
 * filters, so keep the keys stable; labels are for people.
 */
export const REJECT_REASONS: Record<string, string> = {
  personal: 'Личный или учебный проект',
  empty: 'Нет содержания',
  off_topic: 'Не про ИИ',
  not_interesting: 'Неинтересно читателям',
  duplicate: 'Дубль',
  factual: 'Фактические ошибки',
  spam: 'Реклама или пиратство',
  other: 'Другое',
};

/** Validate a rejection reason; "other" and a missing reason need a comment. */
export function rejectReason(value: unknown, comment: string): string | undefined {
  if (value === undefined || value === null || value === '') {
    if (!comment) throw Object.assign(new Error('Choose a rejection reason or write a comment.'), { status: 422 });
    return undefined;
  }
  if (typeof value !== 'string' || !(value in REJECT_REASONS)) {
    throw Object.assign(new Error('Unknown rejection reason'), { status: 422 });
  }
  if (value === 'other' && !comment) {
    throw Object.assign(new Error('Describe the reason in the comment when choosing "other".'), { status: 422 });
  }
  return value;
}

const statuses = new Set(['review', 'revision', 'approved', 'rejected', 'published']);

export function ensureReview(article: Article): Article {
  if (!article.review || typeof article.review !== 'object') article.review = {};
  if (!Array.isArray(article.review.history)) article.review.history = [];
  article.review.revision ||= 0;
  return article;
}

export function applyEditableFields(article: Article, input: any): Article {
  if (!input || typeof input !== 'object') throw Object.assign(new Error('Invalid request body'), { status: 400 });
  if (typeof input.title !== 'string' || !input.title.trim() || input.title.length > 240) {
    throw Object.assign(new Error('Title is required and must be at most 240 characters'), { status: 422 });
  }
  if (typeof input.summary !== 'string' || input.summary.length > 12000) {
    throw Object.assign(new Error('Summary must be a string of at most 12000 characters'), { status: 422 });
  }
  const content = input.content;
  if (!content || typeof content !== 'object') throw Object.assign(new Error('Content is required'), { status: 422 });
  for (const key of ['kids', 'general', 'pro']) {
    if (typeof content[key] !== 'string' || !content[key].trim() || content[key].length > 50000) {
      throw Object.assign(new Error(`content.${key} is required and must be at most 50000 characters`), { status: 422 });
    }
  }
  if (!Array.isArray(input.tags) || input.tags.length > 30 || !input.tags.every((tag: unknown) => typeof tag === 'string' && tag.trim().length <= 50)) {
    throw Object.assign(new Error('Tags must be an array of up to 30 strings'), { status: 422 });
  }
  article.title = input.title.trim();
  article.summary = input.summary.trim();
  article.content = { kids: content.kids.trim(), general: content.general.trim(), pro: content.pro.trim() };
  const tags = (input.tags as string[]).map(tag => tag.trim()).filter(Boolean);
  article.tags = Array.from(new Set<string>(tags));
  return article;
}

export function addEvent(article: Article, action: string, status: string, actor: { login: string; name: string }, comment = '', reason?: string): void {
  ensureReview(article);
  const event: ReviewEvent = { action, status, actor: actor.login, actor_name: actor.name, timestamp: new Date().toISOString(), comment: comment.slice(0, 2000) };
  if (reason) event.reason = reason;
  article.review!.history!.push(event);
  article.review!.history = article.review!.history!.slice(-100);
  if (['approve', 'revision', 'reject'].includes(action)) {
    article.review!.reviewed_by = actor.login;
    article.review!.reviewed_at = event.timestamp;
    article.review!.decision = action;
  }
  article.review!.comment = event.comment;
  if (action === 'reject') article.review!.reject_reason = reason ?? null;
  article.review!.revision = (article.review!.revision || 0) + 1;
  article.status = status as Article['status'];
}

export function validateStatus(status: string): asserts status is Article['status'] {
  if (!statuses.has(status)) throw Object.assign(new Error('Unsupported article status'), { status: 400 });
}
