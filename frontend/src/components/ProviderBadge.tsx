export function ProviderBadge({ provider }: { provider: string }) {
  const label =
    {
      cardsight: 'CardSight',
      local: 'Local',
      mock: 'Mock',
    }[provider.toLowerCase()] ?? provider

  return (
    <span className={`provider-badge provider-badge--${provider.toLowerCase()}`}>
      {label}
    </span>
  )
}
