export function Logo({ light = false }: { light?: boolean }) {
  return (
    <span className="flex items-center gap-2">
      <svg width="30" height="30" viewBox="0 0 32 32" aria-hidden>
        <rect width="32" height="32" rx="9" fill={light ? '#ffffff' : '#0EA5E9'} />
        <path d="M7 21l6-6 4 4 8-9" stroke={light ? '#0EA5E9' : '#fff'} strokeWidth="3" fill="none" strokeLinecap="round" strokeLinejoin="round" />
        <circle cx="25" cy="10" r="2.2" fill={light ? '#0EA5E9' : '#fff'} />
      </svg>
      <span className={`text-xl font-extrabold tracking-tight ${light ? 'text-white' : 'text-navy'}`}>
        Stocca
      </span>
    </span>
  )
}
