export default function Logo({ size = 28, color = 'currentColor' }) {
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden>
      <g fill="none" stroke={color} strokeWidth="4.6" strokeLinecap="round">
        <path d="M38.4 19.2 45.1 1.6M26.9 19.2 21.8 8.6M19.2 25 1 17.9M25.3 36.2 9 42.9M25.6 44.8 18.2 62.1M37.8 40.3 44.8 56.3M45.4 37.8 63.4 46.4M39 26.2 56.3 19.8" />
      </g>
    </svg>
  )
}
