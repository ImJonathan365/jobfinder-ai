export type Health = {
  live: boolean
  ready: boolean
  checkedAt: Date
}

async function check(path: string, expected: string): Promise<boolean> {
  try {
    const response = await fetch(path, { signal: AbortSignal.timeout(6500) })
    return response.ok && (await response.json()).status === expected
  } catch {
    return false
  }
}

export async function checkHealth(): Promise<Health> {
  const [live, ready] = await Promise.all([
    check('/health/live', 'ok'),
    check('/health/ready', 'ready'),
  ])
  return { live, ready, checkedAt: new Date() }
}
