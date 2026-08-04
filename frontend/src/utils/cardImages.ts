import { API_BASE_URL } from '../api/client'
import type { Card } from '../types/card'

export type CardImageSource = 'local' | 'provider' | null

export interface ResolvedCardImage {
  src: string | null
  thumbSrc: string | null
  source: CardImageSource
  label: string | null
}

function absolutize(pathOrUrl: string | null | undefined): string | null {
  if (!pathOrUrl) return null
  if (/^https?:\/\//i.test(pathOrUrl) || pathOrUrl.startsWith('blob:')) {
    return pathOrUrl
  }
  if (pathOrUrl.startsWith('/')) return `${API_BASE_URL}${pathOrUrl}`
  return `${API_BASE_URL}/media/${pathOrUrl.replace(/^\//, '')}`
}

/** Prefer local uploads; fall back to provider image_url. */
export function resolveCardImage(card: Pick<
  Card,
  | 'image_url'
  | 'local_image_path'
  | 'local_image_thumb_path'
  | 'local_image_url'
  | 'local_image_thumb_url'
>): ResolvedCardImage {
  const localFull =
    absolutize(card.local_image_url) || absolutize(card.local_image_path)
  const localThumb =
    absolutize(card.local_image_thumb_url) ||
    absolutize(card.local_image_thumb_path) ||
    localFull

  if (localFull) {
    return {
      src: localFull,
      thumbSrc: localThumb,
      source: 'local',
      label: 'Local upload',
    }
  }

  const provider = absolutize(card.image_url)
  if (provider) {
    return {
      src: provider,
      thumbSrc: provider,
      source: 'provider',
      label: 'Provider image',
    }
  }

  return { src: null, thumbSrc: null, source: null, label: null }
}
