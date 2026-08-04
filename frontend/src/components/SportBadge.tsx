import type { Sport } from '../types/card'
import { titleCase } from '../utils/format'

interface SportBadgeProps {
  sport: Sport
}

export function SportBadge({ sport }: SportBadgeProps) {
  return (
    <span className={`sport-badge sport-badge--${sport}`}>{titleCase(sport)}</span>
  )
}
