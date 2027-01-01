import type { ReactNode } from 'react'

/** Tarjeta base responsive desde 360 px (docs/dashboard.md). */
export function Card({
  title,
  value,
  detail,
  quality,
  children,
  className = '',
}: {
  title: string
  value?: ReactNode
  detail?: ReactNode
  quality?: string[]
  children?: ReactNode
  className?: string
}) {
  return (
    <section className={`pah-card p-5 ${className}`}>
      <h3 className="pah-card-title">{title}</h3>
      {value !== undefined && <p className="pah-card-value">{value}</p>}
      {detail && <p className="pah-card-detail">{detail}</p>}
      {quality && quality.length > 0 && <QualityBadge quality={quality} />}
      {children}
    </section>
  )
}

/** Calidad visible como texto, no solo por color (accesibilidad). */
export function QualityBadge({ quality }: { quality: string[] }) {
  const label = quality.join(' · ')
  const tone = quality.includes('missing')
    ? 'badge-missing'
    : quality.includes('invalid')
      ? 'badge-invalid'
      : quality.some((flag) => ['partial', 'provisional', 'estimated'].includes(flag))
        ? 'badge-warn'
        : 'badge-ok'
  return <span className={`badge ${tone}`}>{label}</span>
}

/** Estado vacío explícito: la ausencia nunca se disfraza de cero. */
export function EmptyState({ message }: { message: string }) {
  return (
    <div className="rounded-2xl border border-dashed border-neutral-300 bg-white/50 p-8 text-center dark:border-neutral-600 dark:bg-neutral-800/50">
      <p className="text-sm text-neutral-500 dark:text-neutral-400">{message}</p>
    </div>
  )
}

/** Cabecera de página con título y descripción. */
export function PageHeader({ title, description }: { title: string; description?: string }) {
  return (
    <header className="mb-5">
      <h1 className="text-xl font-semibold tracking-tight text-neutral-900 dark:text-neutral-50">
        {title}
      </h1>
      {description && (
        <p className="mt-1 text-sm text-neutral-500 dark:text-neutral-400">{description}</p>
      )}
    </header>
  )
}
