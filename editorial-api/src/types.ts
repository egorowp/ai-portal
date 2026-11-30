export interface Env {
  GITHUB_TOKEN: string;
  GITHUB_OWNER: string;
  GITHUB_REPO: string;
  GITHUB_BRANCH: string;
  GITHUB_CONTENT_DIR: string;
  EDITORIAL_ADMIN_PASSWORD: string;
  SESSION_SECRET: string;
  ALLOWED_ORIGIN: string;
  EDITOR_EMAILS: string;
}

export interface Article {
  id: string;
  slug: string;
  title: string;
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
  };
  [key: string]: unknown;
}

export interface ReviewEvent {
  action: string;
  status: string;
  actor: string;
  timestamp: string;
  comment: string;
  commit?: string;
}
