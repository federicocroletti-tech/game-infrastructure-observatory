/** Returns the allowed option equal to `value`, or `fallback` when the value is not one of them. */
export function oneOf<T extends string>(allowed: readonly T[], value: unknown, fallback: T): T {
  return allowed.find((option) => option === value) ?? fallback;
}

/** Like `oneOf`, but `null` means "no filter" (the empty option of a select). */
export function optionalOneOf<T extends string>(allowed: readonly T[], value: unknown): T | null {
  return allowed.find((option) => option === value) ?? null;
}
