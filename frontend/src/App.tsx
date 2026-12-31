/**
 * Personal Analytics Hub: andamiaje de fase 1.
 *
 * Las pantallas reales (Inicio, Actividad, Energía, Visitas, Informes,
 * Ajustes) llegan en la fase 5 del roadmap; aquí solo existe una portada
 * mínima sin datos personales.
 */
export default function App() {
  return (
    <main className="mx-auto flex min-h-screen max-w-2xl flex-col items-center justify-center gap-6 p-6">
      <h1 className="text-3xl font-semibold tracking-tight text-neutral-900 dark:text-neutral-100">
        Personal Analytics Hub
      </h1>
      <p className="text-center text-neutral-600 dark:text-neutral-400">
        Andamiaje de fase 1 (fundamentos e ingesta). El panel llegará en la fase
        5; esta página no muestra datos personales.
      </p>
      <a
        className="rounded-md bg-neutral-900 px-4 py-2 text-sm font-medium text-white hover:bg-neutral-700 dark:bg-neutral-100 dark:text-neutral-900"
        href="/api/v1/sources"
      >
        Estado de fuentes (requiere sesión)
      </a>
    </main>
  )
}
