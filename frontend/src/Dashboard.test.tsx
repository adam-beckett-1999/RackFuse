import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import Dashboard from './Dashboard'
import DeviceConnectionForm from './DeviceConnectionForm'
import Discovery from './Discovery'
import PollingControls from './PollingControls'
import { formatDeviceTime, type DeviceForm, type ManagedDevice } from './devices'

const device: ManagedDevice = {
  id: 1, name: 'Rack UPS', host: 'ups.example.test', port: 161, kind: 'ups',
  model: null, snmp_version: 'v2c', credential_configured: true,
  connection_status: 'connected', last_test_at: '2026-01-01T12:00:00Z',
  sys_description: 'Identity', sys_object_id: '1.2.3',
  apc_enterprise: false, polling_enabled: false, poll_interval_seconds: 60, last_check_source: 'manual',
}
const retry = () => {}

describe('device overview', () => {
  it('shows saved devices and last check outcomes without implying live monitoring', () => {
    const markup = renderToStaticMarkup(<Dashboard isAdmin deviceStatus="ready" onRetry={retry} devices={[
      device,
      { ...device, id: 2, name: 'Rack PDU', kind: 'pdu', model: 'Label', connection_status: 'failed' },
      { ...device, id: 3, name: 'Untested', connection_status: 'untested', last_test_at: null },
    ]} />)

    expect(markup).toContain('These are not power readings.')
    expect(markup).toContain('3 saved devices')
    expect(markup).toContain('Successful checks</span><strong>1</strong>')
    expect(markup).toContain('Failed checks</span><strong>1</strong>')
    expect(markup).toContain('Not yet tested</span><strong>1</strong>')
    expect(markup).toContain('Rack UPS')
    expect(markup).toContain('Rack PDU')
    expect(markup).toContain('Not specified')
    expect(markup).toContain('Model label')
    expect(markup).toContain('Succeeded')
    expect(markup).toContain('Failed')
    expect(markup).toContain('Not tested')
  })

  it('shows a useful empty state and no placeholder readings', () => {
    const markup = renderToStaticMarkup(<Dashboard isAdmin deviceStatus="ready" onRetry={retry} devices={[]} />)
    expect(markup).toContain('No devices configured')
    expect(markup).toContain('href="#managed-devices"')
    expect(markup).not.toContain('Design preview')
    expect(markup).not.toContain('Unavailable')
  })

  it('does not present loading or errors as an empty inventory', () => {
    const loading = renderToStaticMarkup(<Dashboard isAdmin deviceStatus="loading" onRetry={retry} devices={[]} />)
    const error = renderToStaticMarkup(<Dashboard isAdmin deviceStatus="error" onRetry={retry} devices={[]} />)
    expect(loading).toContain('Loading device inventory')
    expect(error).toContain('Unable to load device inventory and activity')
    expect(error).toContain('Retry')
    expect(loading + error).not.toContain('No devices configured')
  })

  it('does not expose device details to viewers', () => {
    const markup = renderToStaticMarkup(<Dashboard isAdmin={false} deviceStatus="ready" onRetry={retry} devices={[device]} />)
    expect(markup).toContain('Device inventory is restricted')
    expect(markup).not.toContain('Rack UPS')
    expect(markup).not.toContain('Successful checks')
  })

  it('interprets SQLite timestamps without a timezone as UTC', () => {
    vi.stubEnv('TZ', 'America/New_York')
    try {
      expect(formatDeviceTime('2026-01-01T12:00:00')).toBe(formatDeviceTime('2026-01-01T12:00:00Z'))
      expect(formatDeviceTime('2026-01-01T12:00:00+02:00')).toBe(formatDeviceTime('2026-01-01T10:00:00Z'))
    } finally {
      vi.unstubAllEnvs()
    }
  })

  it('presents discovery and polling as explicit actions', () => {
    const discovery = renderToStaticMarkup(<Discovery csrfToken="example" disabled={false} onSelect={() => {}} onStart={() => true} />)
    const polling = renderToStaticMarkup(<PollingControls device={device} busy={false} onSave={() => {}} />)
    expect(discovery).toContain('No subnet scanning or automatic adoption')
    expect(discovery).toContain('Read-only community string')
    expect(polling).toContain('Disabled')
    expect(polling).toContain('Enable polling')
    expect(polling).toContain('value="60"')
  })

  it('places discovered-device adoption in discovery without duplicating connection fields', () => {
    const form: DeviceForm = {
      id: null, name: '', host: '192.0.2.1', port: '161', kind: 'pdu', model: '',
      snmp_version: 'v2c', community: '',
    }
    const adoption = <DeviceConnectionForm form={form} busy={false} onChange={() => {}} onSubmit={() => {}} onCancel={() => {}} />
    const markup = renderToStaticMarkup(<Discovery csrfToken="example" disabled={false} onSelect={() => {}} onStart={() => true}>
      {adoption}
    </Discovery>)
    expect(markup).toContain('Add discovered device')
    expect(markup).toContain('192.0.2.1:161 (v2c)')
    expect(markup).toContain('Re-enter the read-only community')
    expect(markup).not.toContain('Host or IP address <input')
    expect(markup).toContain('Cancel add')
  })

  it('keeps connection settings editable for existing devices', () => {
    const form: DeviceForm = {
      id: 1, name: 'Rack UPS', host: '192.0.2.1', port: '161', kind: 'ups', model: '',
      snmp_version: 'v2c', community: '',
    }
    const markup = renderToStaticMarkup(<DeviceConnectionForm form={form} busy={false} onChange={() => {}} onSubmit={() => {}} onCancel={() => {}} />)
    expect(markup).toContain('Edit device connection')
    expect(markup).toContain('Host or IP address')
    expect(markup).toContain('leave blank to keep current')
    expect(markup).toContain('Save device changes')
    expect(markup).toContain('Cancel edit')
  })
})
