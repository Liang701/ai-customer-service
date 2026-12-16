import { onMounted, onUnmounted } from 'vue'
export function usePolling(task: () => Promise<void>, interval = 1600) {
  let timer: number | undefined
  let running = false,
    disposed = false
  async function tick() {
    if (running || disposed) return
    clearTimeout(timer)
    if (document.hidden) return
    running = true
    try {
      await task()
    } finally {
      running = false
      if (!disposed && !document.hidden) timer = window.setTimeout(tick, interval)
    }
  }
  onMounted(() => {
    document.addEventListener('visibilitychange', tick)
    void tick()
  })
  onUnmounted(() => {
    disposed = true
    clearTimeout(timer)
    document.removeEventListener('visibilitychange', tick)
  })
}
