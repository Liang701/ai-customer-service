import { ref, computed, onMounted } from 'vue'
import { admin, api, save, token, warn } from '../api'
import type { Chat, Message, Action } from '../types'
import { usePolling } from './usePolling'
export function useChat() {
  const provider = ref('')
  const chats = ref<Chat[]>([]),
    current = ref<Chat>(),
    messages = ref<Message[]>([])
  const drafts = ref(new Map<string, string>())
  const draft = computed({
    get: () => drafts.value.get(current.value?.id || '') || '',
    set: (value: string) => {
      if (!current.value) return
      if (value) drafts.value.set(current.value.id, value)
      else drafts.value.delete(current.value.id)
    },
  })
  const offline = ref(false),
    menu = ref(false)
  const pending = ref(new Set<string>())
  const blocked = computed(
    () =>
      !current.value ||
      (admin ? current.value.status !== 'HUMAN_ACTIVE' : current.value.busy) ||
      pending.value.has(current.value.id),
  )

  let refreshing = false,
    generation = 0
  async function choose(chat: Chat) {
    if (admin) sessionStorage.setItem('selected', chat.id)
    generation++
    current.value = chat
    messages.value = []
    menu.value = false
    try {
      await sync()
    } catch (e) {
      warn(e)
    }
  }
  async function create() {
    try {
      const c = await api<Chat>('conversations', {})
      chats.value.unshift(c)
      await choose(c)
    } catch (e) {
      warn(e)
    }
  }
  async function sync() {
    const version = generation
    const id = current.value?.id
    if (!id) return
    const last = messages.value.at(-1)?.id || 0
    const data = await api<{ conversation: Chat; messages: Message[] }>(
      'conversations/' + id + '/messages?after_id=' + last,
    )
    if (
      version !== generation ||
      (current.value && data.conversation.updated < current.value.updated)
    )
      return
    current.value = data.conversation
    const extra = data.messages.filter((m) => m.id > (messages.value.at(-1)?.id || 0))
    if (extra.length) {
      messages.value.push(...extra)
    }
  }
  async function refresh() {
    if (refreshing) return
    refreshing = true
    try {
      if (!admin && !token()) save((await api<{ token: string }>('visitors', {})).token)
      chats.value = await api<Chat[]>('conversations')
      if (!current.value && chats.value.length)
        await choose(
          (admin && chats.value.find((c) => c.id === sessionStorage.getItem('selected'))) ||
            chats.value[0],
        )
      else if (!current.value && !admin) await create()
      else await sync()
      offline.value = false
    } catch {
      offline.value = true
    } finally {
      refreshing = false
    }
  }

  usePolling(refresh)
  onMounted(() => {
    fetch('/health/live')
      .then((r) => r.json())
      .then((r) => (provider.value = r.model || r.provider))
      .catch(() => {})
  })
  async function action(op: Action) {
    if (!current.value) return
    try {
      await api((admin ? 'admin/' : '') + 'conversations/' + current.value.id + '/' + op, {})
      await sync()
    } catch (e) {
      warn(e)
    }
  }
  const retries = new Map<string, { content: string; client_id: string }>()
  async function send(text = draft.value) {
    const id = current.value?.id
    if (!id || blocked.value || !text.trim()) return
    pending.value.add(id)
    const prev = retries.get(id)
    const body =
      prev?.content === text.trim()
        ? prev
        : { content: text.trim(), client_id: crypto.randomUUID() }
    draft.value = ''
    try {
      await api(
        (admin ? 'admin/' : '') + 'conversations/' + id + (admin ? '/reply' : '/messages'),
        body,
      )
      retries.delete(id)
      if (current.value?.id === id) await sync().catch(warn)
    } catch (e) {
      retries.set(id, body)
      if (!drafts.value.has(id)) drafts.value.set(id, text)
      warn(e)
    } finally {
      pending.value.delete(id)
    }
  }

  return {
    chats,
    current,
    messages,
    provider,
    offline,
    menu,
    draft,
    drafts,
    blocked,
    choose,
    create,
    action,
    send,
  }
}
