import { EmptyState, PageHeader } from '../components/Card'

/** Informes: llegan en la fase 6 (docs/roadmap.md). */
export function ReportsPage() {
  return (
    <div className="space-y-5">
      <PageHeader title="Informes" description="Resúmenes por correo: llegan en la fase 6." />
      <EmptyState message="Los informes por correo se implementan en la fase 6. Nada se envía todavía." />
      <p className="text-sm text-neutral-500 dark:text-neutral-400">
        Previsto: diario 06:00 (día anterior) y semanal lunes 06:00, con vista previa sin envío y
        deduplicación por periodo. Los envíos están desactivados hasta prueba autorizada.
      </p>
    </div>
  )
}
