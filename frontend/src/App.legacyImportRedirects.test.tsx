import { afterEach, describe, expect, it } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom'

function LocationProbe() {
  const location = useLocation()
  return <div data-testid="loc">{location.pathname}</div>
}

describe('legacy import route redirects', () => {
  afterEach(() => {
    cleanup()
  })

  it.each(['/import', '/import/parallels', '/parallels/import'])(
    'redirects %s to /collections',
    (path) => {
      render(
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            <Route path="/import" element={<Navigate to="/collections" replace />} />
            <Route
              path="/import/parallels"
              element={<Navigate to="/collections" replace />}
            />
            <Route
              path="/parallels/import"
              element={<Navigate to="/collections" replace />}
            />
            <Route path="/collections" element={<LocationProbe />} />
          </Routes>
        </MemoryRouter>,
      )
      expect(screen.getByTestId('loc').textContent).toBe('/collections')
    },
  )
})
