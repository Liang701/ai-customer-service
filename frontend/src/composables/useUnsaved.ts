import { onMounted, onUnmounted, type Ref } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'
export function useUnsaved(dirty: Ref<boolean>) {
  function unload(e: BeforeUnloadEvent) {
    if (dirty.value) {
      e.preventDefault()
      e.returnValue = true
    }
  }
  onMounted(() => window.addEventListener('beforeunload', unload))
  onUnmounted(() => window.removeEventListener('beforeunload', unload))
  const confirmLeave = () => !dirty.value || window.confirm('放弃尚未保存的修改？')
  onBeforeRouteLeave(confirmLeave)
  return confirmLeave
}
