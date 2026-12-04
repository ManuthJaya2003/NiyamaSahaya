interface LogoProps {
  size?: number;
  className?: string;
}

/**
 * NiyamaSahaya brand mark: a shield holding the scales of justice,
 * on a teal gradient. "Niyama" = lawful / proper.
 */
export default function Logo({ size = 44, className }: LogoProps) {
  return (
    <svg
      className={className}
      width={size}
      height={size}
      viewBox="0 0 64 64"
      role="img"
      aria-label="NiyamaSahaya logo"
    >
      <defs>
        <linearGradient id="ns-logo-gradient" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#0aa38f" />
          <stop offset="100%" stopColor="#065f56" />
        </linearGradient>
      </defs>
      <rect x="2" y="2" width="60" height="60" rx="17" fill="url(#ns-logo-gradient)" />
      {/* scales of justice */}
      <g stroke="#ffffff" strokeWidth="2.6" strokeLinecap="round" fill="none">
        <path d="M32 15v26" />
        <path d="M20 21h24" />
        <path d="M32 41c-3 3-8 4.5-12 4" />
        <path d="M32 41c3 3 8 4.5 12 4" />
        <path d="M32 47v4" />
        <path d="M25 51h14" />
      </g>
      <g fill="none" stroke="#ffffff" strokeWidth="2.2" strokeLinecap="round">
        {/* left pan */}
        <path d="M20 21v8" />
        <path d="M14 29a6 6 0 0 0 12 0z" fill="#ffffff" stroke="none" />
        {/* right pan */}
        <path d="M44 21v8" />
        <path d="M38 29a6 6 0 0 0 12 0z" fill="#ffffff" stroke="none" />
      </g>
      <circle cx="32" cy="15" r="2.4" fill="#ffffff" />
    </svg>
  );
}
