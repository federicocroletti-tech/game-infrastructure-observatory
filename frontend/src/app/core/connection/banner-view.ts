import type { ConnectionIssue } from '../connection/connection-status';
import type { TranslationKey } from '../i18n/dictionary';
import type { TranslationParams } from '../i18n/translation';
import { formatClockTime } from '../format/formatters';

export interface BannerView {
  readonly titleKey: TranslationKey;
  readonly detailKey: TranslationKey;
  readonly params: TranslationParams;
  readonly requestId: string | null;
}

/**
 * Banner text for the most severe connection issue. A missing backend, a database outage (503
 * `database_unavailable`), rate limiting and other server errors each get their own wording.
 */
export function bannerView(issue: ConnectionIssue | null, locale: string): BannerView | null {
  if (issue === null) {
    return null;
  }
  const { failure, nextAttemptAt } = issue;
  const time = nextAttemptAt ? formatClockTime(nextAttemptAt, locale) : '—';
  const requestId = failure.requestId;
  switch (failure.kind) {
    case 'unreachable':
      return {
        titleKey: 'banner.unreachable.title',
        detailKey: 'banner.unreachable.detail',
        params: { time },
        requestId,
      };
    case 'database_unavailable':
      return {
        titleKey: 'banner.database.title',
        detailKey: 'banner.database.detail',
        params: { time },
        requestId,
      };
    case 'rate_limited':
      return {
        titleKey: 'banner.rateLimited.title',
        detailKey: 'banner.rateLimited.detail',
        params: { time },
        requestId,
      };
    case 'server':
      return {
        titleKey: 'banner.server.title',
        detailKey: 'banner.server.detail',
        params: { time, status: failure.status ?? 0 },
        requestId,
      };
    case 'unexpected':
      return {
        titleKey: 'banner.unexpected.title',
        detailKey: 'banner.server.detail',
        params: { time },
        requestId,
      };
    case 'client':
      return null;
  }
}
