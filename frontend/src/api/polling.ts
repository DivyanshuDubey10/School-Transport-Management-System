export const RATE_LIMIT_BACKOFF_MS = 30_000

/**
 * Returns a TanStack Query v5 refetchInterval callback that:
 * - Stops polling on 401/403 authorization errors.
 * - Backs off to 30s on HTTP 429, 5xx, or CORS-masked/network errors
 *   (where Axios has no response status).
 * - Uses normalMs otherwise.
 */
export function getErrorAwareRefetchInterval(
  normalMs: number,
  backoffMs: number = RATE_LIMIT_BACKOFF_MS,
) {
  return (query: { state: { status: string; error: unknown } }): number | false => {
    if (query.state.status === 'error') {
      const status = (query.state.error as { response?: { status?: number } } | null)?.response?.status
      if (status === 401 || status === 403) return false
      if (status === 429 || status === undefined || status >= 500) return backoffMs
    }
    return normalMs
  }
}
