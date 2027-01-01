import type { ReactNode } from 'react'

/** Componentes del sistema Nordic Telemetry (docs/design.md, sección 4). */

/** Tarjeta estándar: blanca, borde 1px #C4C5D5, sin sombra. */
export function Card({
  title,
  icon,
  children,
  className = '',
}: {
  title: string
  icon?: string
  children: ReactNode
  className?: string
}) {
  return (
    <section className={`card-outlined ${className}`}>
      <header className="card-header">
        <h3 className="card-title">{title}</h3>
        {icon && (
          <span className="material-symbols-outlined text-ink-variant" aria-hidden="true">
            {icon}
          </span>
        )}
      </header>
      {children}
    </section>
  )
}

/** KPI: valor grande tabular + etiqueta + detalle y pill de calidad opcional. */
export function KpiCard({
  label,
  value,
  detail,
  quality,
  icon,
  accent,
  className = '',
}: {
  label: string
  value: ReactNode
  detail?: ReactNode
  quality?: string[]
  icon?: string
  accent?: 'solar' | 'primary' | 'success'
  className?: string
}) {
  const accentClass =
    accent === 'solar' ? 'text-solar' : accent === 'success' ? 'text-success' : accent === 'primary' ? 'text-primary' : 'text-ink'
  return (
    <section className={`card-outlined ${className}`}>
      <header className="card-header">
        <h3 className="card-title">{label}</h3>
        {icon && (
          <span className={`material-symbols-outlined ${accentClass}`} aria-hidden="true">
            {icon}
          </span>
        )}
      </header>
      <p className={`type-display ${accentClass}`}>{value}</p>
      {detail && <p className="type-body text-ink-variant">{detail}</p>}
      {quality && <QualityPill quality={quality} />}
    </section>
  )
}

/** Insignias de calidad: pill discreta al pie (docs/design.md, regla 4). */
export function QualityPill({ quality }: { quality: string[] }) {
  if (!quality.length) return null
  const label = quality.join(' · ')
  const tone = quality.includes('missing')
    ? 'pill-missing'
    : quality.includes('invalid')
      ? 'pill-missing'
      : quality.some((flag) => ['partial', 'provisional', 'estimated'].includes(flag))
        ? 'pill-warn'
        : 'pill-ok'
  return <span className={`pill ${tone}`}>{label}</span>
}

/** Estado vacío explícito: la ausencia nunca se disfraza de cero. */
export function EmptyState({ message }: { message: string }) {
  return (
    <div className="rounded-[12px] border border-dashed border-line bg-card/60 p-8 text-center">
      <p className="type-body text-ink-variant">{message}</p>
    </div>
  )
}

/** Cabecera de página: título + subtítulo + controles a la derecha. */
export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string
  description?: string
  actions?: ReactNode
}) {
  return (
    <header className="flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="type-headline">{title}</h1>
        {description && <p className="type-body text-ink-variant">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </header>
  )
}

/** Pozo interior para sub-métricas sin bordes adicionales. */
export function InsetWell({ children, className = '' }: { children: ReactNode; className?: string }) {
  return <div className={`inset-well ${className}`}>{children}</div>
}
