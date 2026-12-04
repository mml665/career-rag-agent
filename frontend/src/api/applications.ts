import api from './index'
import type { ApplicationRecord } from './types'

export const listApplications = () =>
  api.get<ApplicationRecord[]>('/applications').then((r) => r.data)

export const addApplication = (data: Partial<ApplicationRecord>) =>
  api.post<ApplicationRecord>('/applications', data).then((r) => r.data)

export const updateApplication = (id: string, data: Partial<ApplicationRecord>) =>
  api.put<ApplicationRecord>(`/applications/${id}`, data).then((r) => r.data)

export const deleteApplication = (id: string) =>
  api.delete(`/applications/${id}`)

export const generateCoverLetter = (id: string) =>
  api.post<{
    cover_letter: string
    followup_email: string
    event: { event_id: string; event_type: string }
  }>(`/applications/${id}/cover-letter`).then((r) => r.data)
