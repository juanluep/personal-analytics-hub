import { Card, EmptyState, PageHeader } from '../components/Card'

/** Informes: llegan en la fase 6 (docs/roadmap.md). Estructura según design.md 5.6. */
export function ReportsPage() {
  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Informes"
        description="Resúmenes automáticos por correo. Fase 6: nada se genera ni envía todavía."
        actions={
          <button type="button" className="btn btn-primary" disabled aria-disabled="true">
            <span className="material-symbols-outlined" aria-hidden="true">
              summarize
            </span>
            Generar informe
          </button>
        }
      />
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card title="Resúmenes por correo" icon="mail">
          <EmptyState message="Pendiente de fase 6: diario 06:00 y semanal lunes 06:00, horarios editables." />
        </Card>
        <Card title="Último resumen generado" icon="preview">
          <EmptyState message="Sin resúmenes todavía: la vista previa sin envío llegará con la fase 6." />
        </Card>
      </div>
      <Card title="Historial de informes" icon="history">
        <EmptyState message="Sin historial. Los envíos permanecen desactivados hasta prueba autorizada." />
      </Card>
    </div>
  )
}
