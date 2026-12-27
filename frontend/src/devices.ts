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
  const timestamp = /(?:z|[+-]\d{2}:\d{2})$/i.test(value) ? value : `${value}Z`
  return new Date(timestamp).toLocaleString()
}
