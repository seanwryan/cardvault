interface FolderIconProps {
  className?: string
}

export function FolderIcon({ className }: FolderIconProps) {
  return (
    <svg
      className={className}
      width="16"
      height="16"
      viewBox="0 0 16 16"
      fill="none"
      aria-hidden="true"
    >
      <path
        d="M1.5 3.5A1.5 1.5 0 0 1 3 2h3.172a1.5 1.5 0 0 1 1.06.44L8.12 3.32A.5.5 0 0 0 8.475 3.5H13A1.5 1.5 0 0 1 14.5 5v7A1.5 1.5 0 0 1 13 13.5H3A1.5 1.5 0 0 1 1.5 12V3.5Z"
        fill="currentColor"
        opacity="0.85"
      />
    </svg>
  )
}
