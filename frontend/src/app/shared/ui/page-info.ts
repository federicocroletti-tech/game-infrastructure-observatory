export interface PageInfo {
  readonly page: number;
  readonly pages: number;
  /** First and last item shown, 1-based; both 0 when there are no items. */
  readonly from: number;
  readonly to: number;
  readonly hasPrevious: boolean;
  readonly hasNext: boolean;
}

export function pageInfo(total: number, limit: number, offset: number): PageInfo {
  const pages = Math.max(1, Math.ceil(total / limit));
  return {
    page: Math.floor(offset / limit) + 1,
    pages,
    from: total === 0 ? 0 : offset + 1,
    to: Math.min(total, offset + limit),
    hasPrevious: offset > 0,
    hasNext: offset + limit < total,
  };
}
