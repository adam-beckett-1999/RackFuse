import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import Dashboard from './Dashboard'

describe('device dashboard preview', () => {
  it('distinguishes unavailable data from live device readings', () => {
    const markup = renderToStaticMarkup(<Dashboard />)

    expect(markup).toContain('Device monitoring is not available yet.')
    expect(markup).toContain('All values below are unavailable, not live readings.')
    expect(markup).toContain('Administrators can explicitly test read-only')
    expect(markup).toContain('There are no live monitoring readings yet.')
    expect(markup).not.toContain('Example UPS')
    expect(markup).not.toContain('Example PDU')
  })

  it('describes model detection without requesting a model', () => {
    const markup = renderToStaticMarkup(<Dashboard />)

    expect(markup).toContain('detect the manufacturer and model from a device query')
    expect(markup).toContain('shown as unknown')
    expect(markup).not.toContain('<input')
  })
})
