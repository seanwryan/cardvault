interface StatusMessageProps {
  tone: 'success' | 'error' | 'info'
  message: string
}

export function StatusMessage({ tone, message }: StatusMessageProps) {
  return (
    <div className={`status-message status-message--${tone}`} role="status">
      {message}
    </div>
  )
}
