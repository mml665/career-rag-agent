import api from './index'

export interface RadarItem {
  id: string
  status: string
  source: string
  title: string
  company: string
  location: string
  url: string
  description: string
  tags: string[]
  posted_at: string
  fetched_at: string
}

export const radarSources = () =>
  api
    .get<Array<{ key: string; label: string; url: string }>>('/radar/sources')
    .then((r) => r.data)

export const radarSettings = () =>
  api
    .get<{ keywords: string[]; sources: Record<string, boolean> }>('/radar/settings')
    .then((r) => r.data)

export const radarUpdateSettings = (data: {
  keywords?: string[]
  sources?: Record<string, boolean>
}) => api.put('/radar/settings', data).then((r) => r.data)

export const radarRefresh = () =>
  api
    .post<{ fetched: number; added: number; errors: string[] }>('/radar/refresh')
    .then((r) => r.data)

export const radarJobs = (params?: { status?: string; keyword?: string }) =>
  api.get<{ items: RadarItem[] }>('/radar/jobs', { params }).then((r) => r.data)

export const radarImportJob = (id: string) =>
  api.post('/radar/jobs/' + id + '/import').then((r) => r.data)

export const radarIgnoreJob = (id: string) =>
  api.delete('/radar/jobs/' + id)
