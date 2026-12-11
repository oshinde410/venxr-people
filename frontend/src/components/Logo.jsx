export default function Logo({ size = 28, color = 'currentColor', src = '/venxr-logo.png', tint = true }) {
  return (
    <img
      src={src}
      width={size}
      height={size}
      alt=""
      aria-hidden="true"
      style={{ objectFit: 'contain', filter: tint && color === '#FFFFFF' ? 'brightness(0) invert(1)' : undefined }}
    />
  )
}
