export function EffortSparks() {
  return (
    <span aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden rounded-full">
      {Array.from({ length: 22 }, (_, i) => (
        <i key={i} className="effort-spark" style={{
          left: `${3 + i * 41 % 93}%`, top: `${14 + i * 31 % 71}%`,
          animationDelay: `-${(i * 0.37) % 1.7}s`,
          animationDuration: `${1.1 + (i % 6) * 0.17}s`,
        }} />
      ))}
    </span>
  )
}
