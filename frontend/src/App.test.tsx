import { describe, expect, it } from 'vitest'
import { render, screen } from '@testing-library/react'
import App from './App'

describe('App (andamiaje de fase 1)', () => {
  it('muestra el título del proyecto', () => {
    render(<App />)
    expect(screen.getByRole('heading', { name: /Personal Analytics Hub/i })).toBeInTheDocument()
  })

  it('no muestra datos personales', () => {
    render(<App />)
    expect(screen.getByText(/no muestra datos personales/i)).toBeInTheDocument()
  })
})
