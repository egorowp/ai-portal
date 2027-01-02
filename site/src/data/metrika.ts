/**
 * Yandex Metrica settings. The counter works only when both values are set:
 * the law asks a site that collects visitor data to say who runs it.
 */
export function metrikaSettings(env: Record<string, string | undefined>) {
  const id = (env.PUBLIC_METRIKA_ID || '').trim();
  const operator = (env.PUBLIC_SITE_OPERATOR || '').trim();
  if (id && !/^\d{5,12}$/.test(id)) {
    console.warn(`PUBLIC_METRIKA_ID must be a number, got "${id}". Yandex Metrica is off.`);
    return null;
  }
  if (id && !operator) {
    console.warn('PUBLIC_METRIKA_ID is set without PUBLIC_SITE_OPERATOR. Yandex Metrica is off.');
    return null;
  }
  return id ? { id, operator } : null;
}

/** Date of the consent text. A new date asks every reader again. */
export const CONSENT_VERSION = '2026-12-29';
/** An answer is kept for a year, then the reader is asked again. */
export const CONSENT_DAYS = 365;

export type Choice = 'yes' | 'no';

export function encodeChoice(choice: Choice, now = Date.now()): string {
  return JSON.stringify({ choice, version: CONSENT_VERSION, at: now });
}

/** The reader's answer, or null when there is none or it is out of date. */
export function decodeChoice(stored: string | null, now = Date.now()): Choice | null {
  try {
    const { choice, version, at } = JSON.parse(stored || '');
    if (version !== CONSENT_VERSION || !(now - at < CONSENT_DAYS * 86_400_000)) return null;
    return choice === 'yes' || choice === 'no' ? choice : null;
  } catch {
    return null;
  }
}
