<script setup lang="ts">
import {
  Plus,
  ChatDotRound,
  Promotion,
  Present,
  SwitchButton,
  Menu as MenuIcon,
} from '@element-plus/icons-vue'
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
  blocked,
  choose,
  create,
  action,
  send,
  signOut,
} = useChat()
</script>
<template>
  <main>
    <nav :class="{ open: menu }">
      <header>
        <i class="mark"><Present /></i><strong>青屿 {{ admin ? '客服工作台' : '礼品采购' }}</strong>
      </header>
      <el-button v-if="!admin" :icon="Plus" type="primary" @click="create">新建会话</el-button>
      <h5>{{ admin ? '全部会话' : '历史会话' }} · {{ chats.length }}</h5>
      <div class="list">
        <button
          v-for="c in chats"
          :key="c.id"
          :class="{ active: c.id === current?.id }"
          @click="choose(c)"
        >
          <ChatDotRound /><span
            >{{ c.title
            }}<small :class="{ waiting: c.status === 'WAITING_HUMAN' }"
              >{{ labels[c.status] }} · {{ clock(c.updated) }}</small
            ></span
          >
        </button>
      </div>
      <footer>
        <small>{{ provider === 'mock' ? '本地演示 · Mock' : provider }}</small>
        <button v-if="admin" @click="signOut"><SwitchButton />退出</button>
        <a v-else href="/admin/conversations" target="_blank" rel="noopener">客服入口 ↗</a>
      </footer>
    </nav>
    <div v-if="menu" class="veil" @click="menu = false"></div>
    <section>
      <header>
        <button class="mobile" aria-label="会话列表" @click="menu = !menu"><MenuIcon /></button>
        <strong>{{ admin ? '会话中心' : '小屿' }}</strong>
        <small v-if="offline" class="waiting">连接中断，正在重试</small>
        <small v-else-if="current" class="status">● {{ labels[current.status] }}</small>

        <div v-if="current" class="actions">
          <slot name="actions" :chat="current" :action="action" />
        </div>
      </header>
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
