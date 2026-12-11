export default function Logo({ size = 28, color = 'currentColor' }) {
  return (
    <img
      src="/venxr-logo.png"
      width={size}
      height={size}
      alt=""
      aria-hidden="true"
      style={{ objectFit: 'contain', filter: color === '#FFFFFF' ? 'brightness(0) invert(1)' : undefined }}
    />
  )
}
