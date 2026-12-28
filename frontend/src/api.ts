export function message(error: unknown) {
  return error instanceof Error ? error.message : 'Something went wrong. Please try again.'
}

export async function request<T>(path: string, method = 'GET', body?: unknown): Promise<{ data: T, status: number }> {
  const response = await fetch('/api/v1' + path, {
    method,
    signal: AbortSignal.timeout(15000),
    headers: body ? { 'Content-Type': 'application/json', 'X-JobFinder-Request': '1' } : {},
    body: body ? JSON.stringify(body) : undefined,
  })
  const result = await response.json()
  if (!response.ok) throw new Error(result.error?.message ?? 'Request failed. Check system status.')
  return { data: result, status: response.status }
}

export async function api<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  return (await request<T>(path, method, body)).data
}

export type Page<T> = { items: T[], total: number, limit: number, offset: number }

export const modes = ['remote', 'hybrid', 'on_site']

export function label(value: string) {
  return value[0].toUpperCase() + value.slice(1).replaceAll('_', ' ')
}

export function localDate(value: string) {
  return new Date(value).toLocaleDateString('en-US', {
    timeZone: 'America/Costa_Rica', month: 'short', day: 'numeric', year: 'numeric',
  })
}
