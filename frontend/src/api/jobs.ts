import api from './index'
import type { JobPosting, AtsReport } from './types'

export const listJobs = () =>
  api.get<JobPosting[]>('/jobs').then((r) => r.data)

export const addJob = (data: Partial<JobPosting>) =>
  api.post<JobPosting>('/jobs', data).then((r) => r.data)

export const deleteJob = (id: string) =>
  api.delete(`/jobs/${id}`)

export const getAtsReport = (jobId: string) =>
  api.get<AtsReport>(`/jobs/${jobId}/ats-report`).then((r) => r.data)

export const importJob = (data: { text?: string; url?: string }) =>
  api.post<JobPosting>('/jobs/import', data).then((r) => r.data)
