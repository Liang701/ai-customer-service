export type Chat = {
  id: string
  title: string
  agent_name: string
  agent_role: string
  busy: boolean
  updated: number
  status: 'AI_ACTIVE' | 'WAITING_HUMAN' | 'HUMAN_ACTIVE'
  context: { product_skus?: string[]; quantity?: number; expected_delivery?: string }
}
export type Message = {
  id: number
  role: 'customer' | 'ai' | 'human' | 'system'
  content: string
  created: number
  citations: string[]
}

export type Action = 'handoff' | 'takeover' | 'resume'
