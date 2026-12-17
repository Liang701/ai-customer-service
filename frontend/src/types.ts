export type Chat = {
  id: string
  title: string
  agent_name: string
  agent_role: string
  welcome: string
  agent_version: number
  customer_deleted_at?: number
  sources?: Record<string, number>
  items?: {
    sku: string
    color?: string
    quantity: number
    unit: string
    source: number
    calculation: string
    confirmation?: number
    color_source?: number
  }[]
  totals?: Record<string, number>
  change?: {
    sku: string
    color?: string
    quantity: number
    unit: string
    source: number
    action: string
    confirmation?: number
    choices: string[]
  }
  clarification?: string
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
