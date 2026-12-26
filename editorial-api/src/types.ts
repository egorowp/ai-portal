export interface Env {
  GITHUB_TOKEN: string;
  GITHUB_OWNER: string;
  GITHUB_REPO: string;
  GITHUB_BRANCH: string;
  GITHUB_CONTENT_DIR: string;
  /** Library root with one folder per category; defaults to data/library. */
  GITHUB_LIBRARY_DIR?: string;
  /** JSON object of personal editor accounts; see auth.ts. */
  EDITOR_ACCOUNTS?: string;
  /** Legacy single shared password, used only when EDITOR_ACCOUNTS is not set. */
  EDITORIAL_ADMIN_PASSWORD?: string;
  SESSION_SECRET: string;
  /** Comma-separated list of site origins that may call the API. */
  ALLOWED_ORIGIN: string;
  /** Cloudflare Rate Limiting binding from wrangler.toml; absent in tests and old deployments. */
  LOGIN_LIMITER?: RateLimiter;
}

export interface RateLimiter {
  limit(options: { key: string }): Promise<{ success: boolean }>;
}

export interface Article {
  id: string;
  slug: string;
  title: string;
  /** Title of the source, kept when the agent wrote a Russian headline. */
  original_title?: string;
  url: string;
  source?: string;
  published_at?: string | null;
  description?: string;
  summary?: string;
  content?: { kids?: string; general?: string; pro?: string };
  tags?: string[];
  status: 'review' | 'revision' | 'approved' | 'rejected' | 'published';
  review?: {
    assigned_to?: string | null;
    reviewed_by?: string | null;
    reviewed_at?: string | null;
    decision?: string | null;
    comment?: string | null;
    revision?: number;
    history?: ReviewEvent[];
    reject_reason?: string | null;
  };
  [key: string]: unknown;
}

export interface ReviewEvent {
  action: string;
  status: string;
  actor: string;
  actor_name?: string;
  timestamp: string;
  comment: string;
  /** Rejection category, one of REJECT_REASONS in review.ts. */
  reason?: string;
  commit?: string;
}
