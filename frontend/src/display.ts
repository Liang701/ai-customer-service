export const labels = {
  AI_ACTIVE: 'AI 服务中',
  WAITING_HUMAN: '等待人工',
  HUMAN_ACTIVE: '人工服务中',
}
export const clock = (n: number) =>
  new Date(n * 1000).toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
