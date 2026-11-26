import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type { ActionResult, EntryRow, OverviewResult, PageResult } from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}?${query}`)
  if (!response.ok) throw new Error('业务数据读取失败')
  return await response.json()
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}

export type SourceTraceResponse = {
  ok: boolean
  message?: string
  [key: string]: unknown
}

export async function sourceTraceGet(path: string): Promise<SourceTraceResponse> {
  const response = await request(path)
  const body = (await response.json().catch(() => ({}))) as SourceTraceResponse
  if (!response.ok || body.ok === false) {
    throw new Error(String(body.message ?? '来源视图读取失败'))
  }
  return body
}

export async function sourceTracePost(
  path: string,
  values: Record<string, unknown> = {},
): Promise<SourceTraceResponse> {
  const response = await request(path, {
    method: 'POST',
    body: JSON.stringify(values),
  })
  const body = (await response.json().catch(() => ({}))) as SourceTraceResponse
  if (!response.ok || body.ok === false) {
    throw new Error(String(body.message ?? '来源追查操作失败'))
  }
  return body
}

export function sourceMaterialBytesUrl(materialNo: string): string {
  return `/api/source-trace/materials/${encodeURIComponent(materialNo)}/bytes`
}
