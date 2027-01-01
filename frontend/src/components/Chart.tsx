import { useEffect, useRef } from 'react'
import type { EChartsOption } from 'echarts'

/** Envoltorio mínimo de ECharts con limpieza y redimensionado. */
export function Chart({ option, height = 280 }: { option: EChartsOption; height?: number }) {
  const container = useRef<HTMLDivElement>(null)
  const chart = useRef<ReturnType<typeof import('echarts').init> | null>(null)

  useEffect(() => {
    let observer: ResizeObserver | null = null
    let disposed = false
    import('echarts').then((echarts) => {
      if (disposed || !container.current) return
      chart.current = echarts.init(container.current)
      chart.current.setOption(option)
      observer = new ResizeObserver(() => chart.current?.resize())
      observer.observe(container.current)
    })
    return () => {
      disposed = true
      observer?.disconnect()
      chart.current?.dispose()
      chart.current = null
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    chart.current?.setOption(option, true)
  }, [option])

  return <div ref={container} style={{ width: '100%', height }} role="img" aria-label="Gráfico" />
}
