export const week = ['周一', '周二', '周三', '周四', '周五', '周六', '周日']
export const slots = ['早班', '午班', '晚班']
export const rent = 700
export const living = 35
export const jobs = {
  taxi: { name: '开网约车', gross: 148, cost: 58, bonus: 30 },
  rider: { name: '送外卖', gross: 90, cost: 10, bonus: 30 },
  guard: { name: '当保安', gross: 95, cost: 0, bonus: 0 },
}

export type Job = keyof typeof jobs
export type Place = 'south_gate.tree' | 'south_gate.awning'
export type DriveStage = 'pickup' | 'hospital' | 'ride'
export type Phase = 'home' | DriveStage | 'kitchen' | 'door' | 'shelf' | 'wait'
  | 'patrol' | 'receipt' | 'end'
export type Action = Job | Place | 'reset' | 'skip' | 'sleep' | 'arrive' | 'smooth'
  | 'hard' | 'collect' | 'message' | 'stay' | 'deliver' | 'next'

export interface Entry {
  day: number
  slot: number
  label: string
  amount: number
  job?: Job
  note?: string
}

export interface Game {
  version: number
  day: number
  slot: number
  shifts: number
  phase: Phase
  stool: Place
  cash: number
  debt: number
  ledger: Entry[]
}
