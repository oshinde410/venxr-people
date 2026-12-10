/** Placeholder Venxr mark; swap for the official logo files when the mentor shares them. */
export default function Logo({ size = 28, color = 'currentColor' }) {
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden>
      <g stroke={color} strokeWidth="6" strokeLinecap="round">
        <path d="M10 32h44M32 10v44M16.4 16.4l31.2 31.2M47.6 16.4 16.4 47.6" />
      </g>
    </svg>
  )
}
