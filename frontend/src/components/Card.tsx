import type { ReactNode } from 'react'

/** Tarjeta base responsive desde 360 px (docs/dashboard.md). */
export function Card({
  title,
  value,
  detail,
  quality,
  children,
}: {
  title: string
  value?: ReactNode
  detail?: ReactNode
  quality?: string[]
  children?: ReactNode
}) {
  return (
    <section className="rounded-xl border border-neutral-200 bg-white p-4 shadow-sm dark:border-neutral-700 dark:bg-neutral-800">
      <h3 className="text-sm font-medium text-neutral-500 dark:text-neutral-400">{title}</h3>
      {value !== undefined && (
        <p className="mt-1 text-2xl font-semibold tracking-tight text-neutral-900 dark:text-neutral-50">
          {value}
        </p>
      )}
      {detail && <p className="mt-1 text-sm text-neutral-600 dark:text-neutral-300">{detail}</p>}
      {quality && quality.length > 0 && <QualityBadge quality={quality} />}
      {children}
    </section>
  )
}

/** Calidad visible como texto, no solo por color (accesibilidad). */
export function QualityBadge({ quality }: { quality: string[] }) {
  const label = quality.join(' · ')
  const tone =
    quality.includes('missing')
      ? 'bg-neutral-100 text-neutral-700 dark:bg-neutral-700 dark:text-neutral-200'
      : quality.includes('invalid')
        ? 'bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-100'
        : quality.includes('partial') || quality.includes('provisional') || quality.includes('estimated')
          ? 'bg-amber-100 text-amber-800 dark:bg-amber-900 dark:text-amber-100'
          : 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900 dark:text-emerald-100'
  return <span className={`mt-2 inline-block rounded px-2 py-0.5 text-xs ${tone}`}>{label}</span>
}

/** Estado vacío explícito: la ausencia nunca se disfraza de cero. */
export function EmptyState({ message }: { message: string }) {
  return (
    <p className="rounded-lg border border-dashed border-neutral-300 p-6 text-center text-sm text-neutral-500 dark:border-neutral-600 dark:text-neutral-400">
      {message}
    </p>
  )
}
