export type OutputLine = {
  index: number
  voltage_v: number | null
  current_a: number | null
  power_w: number | null
  load_percent: number | null
}

export type Measurements = {
  agent_uptime_ticks: number | null
  battery_status: number | null
  battery_minutes: number | null
  battery_charge_percent: number | null
  battery_voltage_v: number | null
  battery_current_a: number | null
  output_source: number | null
  output_lines: OutputLine[]
  output_truncated: boolean
  warnings: string[]
}

export type ManagedDevice = {
  id: number
  name: string
  host: string
  port: number
  kind: 'ups' | 'pdu'
  model: string | null
  snmp_version: 'v1' | 'v2c'
  credential_configured: boolean
  connection_status: 'untested' | 'connected' | 'failed'
  last_test_at: string | null
  sys_description: string | null
  sys_object_id: string | null
  apc_enterprise: boolean
  polling_enabled: boolean
  poll_interval_seconds: number
  last_check_source: 'manual' | 'poll' | null
  measurements_enabled: boolean
  measurements_at: string | null
  measurements_status: 'ok' | 'partial' | 'failed' | null
  measurements: Measurements | null
}

export type DeviceForm = {
  id: number | null
  name: string
  host: string
  port: string
  kind: 'ups' | 'pdu'
  model: string
  snmp_version: 'v1' | 'v2c'
  community: string
}

export function formatDeviceTime(value: string) {
  return new Date(deviceTimestamp(value)).toLocaleString()
}

export function deviceTimestamp(value: string) {
  const timestamp = /(?:z|[+-]\d{2}:\d{2})$/i.test(value) ? value : `${value}Z`
  return new Date(timestamp).getTime()
}
