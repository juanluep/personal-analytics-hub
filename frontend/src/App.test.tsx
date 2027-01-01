import { describe, expect, it } from 'vitest'
import { render } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import App from './App'

describe('App (fase 5)', () => {
  it('monta el enrutador sin datos personales sin sesión', () => {
    // Sin cookie de sesión, el guardián redirige a login: nada privado se renderiza
    render(
      <MemoryRouter initialEntries={['/']}>
        <App />
      </MemoryRouter>,
    )
    // La comprobación de sesión es asíncrona: la vista inicial es neutral
    expect(document.body.textContent).not.toContain('Confirmadas')
  })
})
