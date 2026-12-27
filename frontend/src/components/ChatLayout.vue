<script setup lang="ts">
import { computed, ref } from 'vue'
import { Plus, ChatDotRound, Promotion, Present, Menu as MenuIcon } from '@element-plus/icons-vue'
import MessageStream from './MessageStream.vue'
import { admin } from '../api'
import { clock, labels } from '../display'
import { useChat } from '../composables/useChat'
const {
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
} = useChat()
const keyword = ref('')
const queue = ref('all')
const filters = [
  ['all', '全部'],
  ['pending', '待处理'],
  ['HUMAN_ACTIVE', '人工'],
  ['AI_ACTIVE', 'AI'],
]
const pendingCount = computed(() => chats.value.filter((c) => c.needs_reply).length)
const visible = computed(() => {
  if (!admin) return chats.value
  const q = keyword.value.trim().toLowerCase()
  return chats.value.filter((c) => {
    const matches =
      queue.value === 'all' ||
      (queue.value === 'pending' ? c.needs_reply : c.status === queue.value)
    return (
      matches &&
      [c.title, c.id, c.preview, ...(c.context.product_skus || [])].some((v) =>
        v?.toLowerCase().includes(q),
      )
    )
  })
})
function clearFilters() {
  keyword.value = ''
  queue.value = 'all'
}
</script>
<template>
  <main class="chat">
    <nav :class="{ open: menu }">
      <header v-if="!admin">
        <i class="mark"><Present /></i><strong>青屿礼品采购</strong>
      </header>
      <el-button v-if="!admin" :icon="Plus" type="primary" @click="create">新建会话</el-button>
      <div v-if="admin" class="queue">
        <div class="queue-heading">
          <b>会话中心</b><small>{{ visible.length }} / {{ chats.length }}</small>
        </div>
        <el-input
          v-model="keyword"
          aria-label="搜索会话"
          placeholder="搜索标题、款号或最近消息"
          clearable
        />
        <div class="filters">
          <button
            v-for="[key, name] in filters"
            :key="key"
            :aria-pressed="queue === key"
            @click="queue = key"
          >
            {{ name }}<b v-if="key === 'pending'"> {{ pendingCount }}</b>
          </button>
        </div>
      </div>
      <h5 v-else>历史会话 · {{ chats.length }}</h5>
      <div class="list">
        <button
          v-for="c in visible"
          :key="c.id"
          :class="{ active: c.id === current?.id }"
          @click="choose(c)"
        >
          <ChatDotRound v-if="!admin" /><span
            ><b v-if="drafts.has(c.id)" class="waiting">[草稿] </b>{{ c.title
            }}<small v-if="c.preview && c.preview !== c.title" class="preview">{{
              c.preview
            }}</small>
            <small :class="{ waiting: c.needs_reply || c.status === 'WAITING_HUMAN' }"
              >{{ c.needs_reply && c.status === 'HUMAN_ACTIVE' ? '待回复' : labels[c.status] }} ·
              {{ clock(c.updated) }}</small
            ></span
          >
        </button>
        <div class="no-match" v-if="admin && !visible.length">
          <p>{{ chats.length ? '没有匹配的会话' : '暂无会话' }}</p>
          <el-button v-if="chats.length" link type="primary" @click="clearFilters"
            >清除筛选</el-button
          >
        </div>
      </div>
      <footer>
        <small>{{ provider === 'mock' ? '本地演示 · Mock' : provider }}</small>

        <a v-if="!admin" href="/admin/conversations" target="_blank" rel="noopener">客服入口 ↗</a>
      </footer>
    </nav>
    <div v-if="menu" class="veil" @click="menu = false"></div>
    <section>
      <header>
        <button class="mobile" aria-label="会话列表" @click="menu = !menu"><MenuIcon /></button>
        <strong class="chat-title" :title="current?.title">{{
          admin ? current?.title || '会话中心' : current?.agent_name
        }}</strong>
        <small v-if="offline" class="waiting">连接中断，正在重试</small>
        <small v-else-if="current" class="status">● {{ labels[current.status] }}</small>

        <div v-if="current" class="actions">
          <slot name="actions" :chat="current" :action="action" />
        </div>
      </header>
      <div
        v-if="
          admin &&
          current &&
          (keyword || queue !== 'all') &&
          !visible.some((c) => c.id === current?.id)
        "
        class="filter-note"
      >
        当前会话不在筛选结果中 <button @click="clearFilters">清除筛选</button>
      </div>
      <MessageStream :current="current" :messages="messages" @send="send" />
      <div v-if="current" class="compose">
        <textarea
          aria-label="消息"
          v-model="draft"
          :disabled="blocked"
          :placeholder="
            admin && blocked ? '接管后即可回复' : blocked ? '正在处理…' : '输入消息，Enter 发送'
          "
          maxlength="2000"
          @keydown.enter.exact="!$event.isComposing && ($event.preventDefault(), send())"
        ></textarea>
        <el-button
          type="primary"
          :icon="Promotion"
          :disabled="blocked || !draft.trim()"
          @click="send()"
          >发送</el-button
        >
      </div>
    </section>
    <slot v-if="current" name="summary" :chat="current" />
  </main>
</template>
