import type { ApiValidationError } from '../types/card'

const DEFAULT_API_BASE_URL = 'http://127.0.0.1:8000'

export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, '') || DEFAULT_API_BASE_URL

export class ApiError extends Error {
  status: number
  detail: ApiValidationError['detail']

  constructor(status: number, detail: ApiValidationError['detail'], message?: string) {
    super(message ?? formatApiDetail(detail))
    this.name = 'ApiError'
    this.status = status
    this.detail = detail
  }
}

export function formatApiDetail(detail: ApiValidationError['detail']): string {
  if (typeof detail === 'string') {
    return detail
  }

  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        const field = item.loc.filter((part) => part !== 'body').join('.')
        return field ? `${field}: ${item.msg}` : item.msg
      })
      .join('\n')
  }

  if (detail && typeof detail === 'object') {
    const record = detail as { message?: unknown; code?: unknown }
    if (typeof record.message === 'string' && record.message.trim()) {
      return record.message
    }
    if (typeof record.code === 'string' && record.code.trim()) {
      return record.code
    }
  }

  return 'An unexpected error occurred'
}

async function parseError(response: Response): Promise<ApiError> {
  try {
    const data = (await response.json()) as ApiValidationError
    return new ApiError(response.status, data.detail ?? response.statusText)
  } catch {
    return new ApiError(response.status, response.statusText || 'Request failed')
  }
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const headers = new Headers(options.headers)

  if (options.body && !(options.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }

  let response: Response
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      headers,
    })
  } catch {
    throw new ApiError(
      0,
      'Could not connect to the CardVault API. Make sure the backend is running on port 8000.',
    )
  }

  if (!response.ok) {
    throw await parseError(response)
  }

  if (response.status === 204) {
    return undefined as T
  }

  return (await response.json()) as T
}
