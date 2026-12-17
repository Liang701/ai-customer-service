import { ref, computed, onMounted } from 'vue'
import { ElMessageBox } from 'element-plus'
import { admin, api, save, token, warn } from '../api'
import type { Chat, Message, Action } from '../types'
import { usePolling } from './usePolling'
function newClientId() {
  const source = globalThis.crypto
  if (source && typeof source.randomUUID === 'function') return source.randomUUID()
  const bytes = new Uint8Array(16)
  if (source && typeof source.getRandomValues === 'function') source.getRandomValues(bytes)
  else for (let i = 0; i < bytes.length; i++) bytes[i] = Math.floor(Math.random() * 256)
  return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('')
}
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
      !!current.value.customer_deleted_at ||
      (admin ? current.value.status !== 'HUMAN_ACTIVE' : current.value.busy) ||
      pending.value.has(current.value.id),
  )
  const locked = computed(
    () =>
      !current.value ||
      !!current.value.customer_deleted_at ||
      (admin && current.value.status !== 'HUMAN_ACTIVE'),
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
      const version = generation
      const list = await api<Chat[]>('conversations')
      if (version !== generation) return
      chats.value = list
      if (current.value && !list.some((c) => c.id === current.value?.id)) {
        generation++
        drafts.value.delete(current.value.id)
        retries.delete(current.value.id)
        current.value = undefined
        messages.value = []
      }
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
    const prev = retries.get(id)
    const content = text.trim()
    const body =
      prev?.content === content
        ? prev
        : { content, client_id: newClientId() }
    pending.value.add(id)
    if (text === draft.value) draft.value = ''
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

  async function removeChat(chat: Chat) {
    if (admin || !chat) return
    try {
      await ElMessageBox.confirm(
        '删除后你将无法查看或继续此会话，客服端仍保留服务记录。',
        '删除「' + chat.title + '」？',
        { confirmButtonText: '确认删除', cancelButtonText: '取消', type: 'warning' },
      )
    } catch {
      return
    }
    try {
      await api('conversations/' + chat.id, undefined, 'DELETE')
      generation++
      drafts.value.delete(chat.id)
      retries.delete(chat.id)
      chats.value = chats.value.filter((c) => c.id !== chat.id)
      if (current.value?.id === chat.id) {
        current.value = undefined
        messages.value = []
        if (chats.value.length) await choose(chats.value[0])
        else await create()
      }
    } catch (e) {
      warn(e)
    }
  }
  return {
    removeChat,
    chats,
    current,
    messages,
    provider,
    offline,
    menu,
    draft,
    drafts,
    blocked,
    locked,
    choose,
    create,
    action,
    send,
  }
}
