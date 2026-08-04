import { API_BASE_URL, ApiError, formatApiDetail } from './client'

export interface UploadedCardImage {
  local_image_path: string
  local_image_thumb_path: string
  url: string
  thumb_url: string
}

export async function uploadCardImage(file: File): Promise<UploadedCardImage> {
  const body = new FormData()
  body.append('file', file)

  const response = await fetch(`${API_BASE_URL}/api/media/images`, {
    method: 'POST',
    body,
  })

  if (!response.ok) {
    try {
      const data = (await response.json()) as { detail?: unknown }
      throw new ApiError(
        response.status,
        (data.detail as never) ?? response.statusText,
        formatApiDetail((data.detail as never) ?? response.statusText),
      )
    } catch (err) {
      if (err instanceof ApiError) throw err
      throw new ApiError(response.status, response.statusText || 'Upload failed')
    }
  }

  return (await response.json()) as UploadedCardImage
}

export function mediaUrl(pathOrUrl: string | null | undefined): string | null {
  if (!pathOrUrl) return null
  if (/^https?:\/\//i.test(pathOrUrl) || pathOrUrl.startsWith('blob:')) {
    return pathOrUrl
  }
  if (pathOrUrl.startsWith('/')) {
    return `${API_BASE_URL}${pathOrUrl}`
  }
  return `${API_BASE_URL}/media/${pathOrUrl.replace(/^\//, '')}`
}
