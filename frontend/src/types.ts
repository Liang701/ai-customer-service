export type Chat = {
  id: string
  title: string
  agent_name: string
  agent_role: string
  busy: boolean
  needs_reply?: boolean
  preview?: string
  updated: number
  status: 'AI_ACTIVE' | 'WAITING_HUMAN' | 'HUMAN_ACTIVE'
  context: {
    product_skus?: string[]
    quantity?: number
    unit?: string
    color?: string
    customization?: string
    expected_delivery?: string
  }
}
export type Message = {
  id: number
  role: 'customer' | 'ai' | 'human' | 'system'
  content: string
  created: number
  citations: string[]
  citation_versions: Record<string, number>
}

export type Action = 'handoff' | 'takeover' | 'resume'
