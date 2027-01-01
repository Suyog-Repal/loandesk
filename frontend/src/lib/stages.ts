import type { ApplicationList, ApplicationSummary, Outcome } from './api'

/** Where a file stands. Each application is in exactly one stage, so the stages add up to the total. */
export type Stage = 'pending' | 'processing' | 'approved' | 'referred' | 'rejected'

const decided: Record<Outcome, Stage> = { APPROVE: 'approved', REFER: 'referred', REJECT: 'rejected' }

export const stageOf = (a: Pick<ApplicationSummary, 'status' | 'outcome'>): Stage =>
  a.outcome ? decided[a.outcome] : a.status === 'processing' ? 'processing' : 'pending'

/** Colour always comes with the word. Plum is work in progress, never an outcome. */
export const stages: Record<Stage, { label: string; bar: string }> = {
  pending: { label: 'Pending', bar: 'bg-[#b9a8ae]' },
  processing: { label: 'Processing', bar: 'bg-plum' },
  approved: { label: 'Approved', bar: 'bg-approve' },
  referred: { label: 'Referred', bar: 'bg-[#b07a1c]' },
  rejected: { label: 'Rejected', bar: 'bg-reject' },
}
export const stageNames = Object.keys(stages) as Stage[]
export const isStage = (value: string | null): value is Stage => value !== null && value in stages

export function median(values: number[]) {
  const sorted = [...values].sort((a, b) => a - b), middle = sorted.length >> 1
  return sorted.length === 0 ? null : sorted.length % 2 ? sorted[middle]! : (sorted[middle - 1]! + sorted[middle]!) / 2
}

/** Lists refresh every five seconds, but only while a file is being processed. */
export const whileProcessing = (list: ApplicationList) => list.counts.processing ? 5000 : null
