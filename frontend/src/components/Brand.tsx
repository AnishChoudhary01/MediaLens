export function LensMark({ className = '' }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 48 48" fill="none" aria-hidden="true">
      <path
        d="M37.8 15.6A16 16 0 0 0 8 24a16 16 0 0 0 24.4 13.8"
        stroke="currentColor"
        strokeWidth="5.5"
        strokeLinecap="round"
      />
      <path
        d="m33 31 8 8M14 13l6 6M29 8l-3 9"
        stroke="currentColor"
        strokeWidth="5.5"
        strokeLinecap="round"
      />
      <circle cx="24" cy="24" r="6" fill="currentColor" />
      <circle cx="38" cy="11" r="4" fill="#C8F65D" />
    </svg>
  )
}

export function HeroLens() {
  return (
    <svg className="hero-lens" viewBox="0 0 260 260" fill="none" aria-hidden="true">
      <circle cx="130" cy="130" r="105" stroke="#9279F1" strokeWidth="1" />
      <circle cx="130" cy="130" r="78" stroke="#B2A0F7" strokeWidth="28" />
      <path d="M130 52a78 78 0 0 1 78 78" stroke="#C8F65D" strokeWidth="28" />
      <circle cx="130" cy="130" r="38" fill="#C8F65D" />
      <path d="m184 184 44 44" stroke="#C8F65D" strokeWidth="26" strokeLinecap="round" />
      <path d="M28 42v20M18 52h20M222 24v16M214 32h16" stroke="white" strokeWidth="2" />
      <circle cx="43" cy="205" r="7" fill="#E2D9FF" />
      <circle cx="233" cy="94" r="4" fill="white" />
    </svg>
  )
}
