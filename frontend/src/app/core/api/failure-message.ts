import type { TranslationKey } from '../i18n/dictionary';
import type { TranslationParams } from '../i18n/translation';
import { ApiFailure } from './api-failure';

export interface FailureMessage {
  readonly key: TranslationKey;
  readonly params: TranslationParams;
}

/** Text for a failed request, shown inside the page section that failed. */
export function failureMessage(failure: ApiFailure): FailureMessage {
  const status = failure.status ?? 0;
  switch (failure.kind) {
    case 'unreachable':
      return { key: 'error.unreachable', params: {} };
    case 'database_unavailable':
      return { key: 'error.database', params: {} };
    case 'rate_limited':
      return { key: 'error.rateLimited', params: {} };
    case 'server':
      return { key: 'error.server', params: { status } };
    case 'client':
      return status === 404
        ? { key: 'error.notFound', params: {} }
        : { key: 'error.client', params: { status } };
    case 'unexpected':
      return { key: 'error.unexpected', params: {} };
  }
}
