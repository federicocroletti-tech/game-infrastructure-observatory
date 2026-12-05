import { HttpParams } from '@angular/common/http';

export type QueryValue = string | number | boolean | null | undefined;

/** Drops `null`, `undefined` and empty values so that unset filters are not sent to the API. */
export function toHttpParams(values: Readonly<Record<string, QueryValue>>): HttpParams {
  return Object.entries(values).reduce(
    (params, [key, value]) =>
      value === null || value === undefined || value === ''
        ? params
        : params.set(key, String(value)),
    new HttpParams(),
  );
}
