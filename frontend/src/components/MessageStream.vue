<script setup lang="ts">
import { watch, ref } from 'vue'
import { Present } from '@element-plus/icons-vue'
import type { Message, Chat } from '../types'
import { clock } from '../display'
import { admin } from '../api'
const props = defineProps<{ messages: Message[]; current?: Chat }>()
const emit = defineEmits<{ send: [text: string] }>()
const scroll = ref<HTMLElement>()
watch(
  () => props.messages.at(-1)?.id,
  () => {
    if (scroll.value) scroll.value.scrollTop = scroll.value.scrollHeight
  },
  { flush: 'post' },
)
const names = { customer: '客户', ai: 'AI', human: '人工客服', system: '系统' }
const prompts = [
  '200 个带拉链的帆布袋有哪些颜色？',
  '保温杯有哪些款式？',
  '两款样品一次申请怎么收费？',
]
</script>
<template>
  <div class="stream" aria-live="polite" ref="scroll">
    <div v-if="!messages.length" class="welcome">
      <i class="mark"><Present /></i>
      <h1>
        {{
          admin ? '等待客户咨询' : current?.welcome || '您好，我是' + (current?.agent_name || '…')
        }}
      </h1>
      <p>
        {{
          admin
            ? '客户发来消息后，您可以在这里接管会话。'
            : '告诉我采购需求，我可以帮您选款、比较商品或了解样品费用。'
        }}
      </p>
      <template v-if="!admin"
        ><button v-for="p in prompts" :key="p" @click="emit('send', p)">
          {{ p }} <span>↗</span>
        </button></template
      >
    </div>
    <article
      v-for="m in messages"
      :key="m.id"
      :id="'msg-' + m.id"
      :data-role="m.role"
      :class="{ mine: m.role === (admin ? 'human' : 'customer'), event: m.role === 'system' }"
    >
      <small v-if="m.role !== 'system'"
        >{{ m.role === 'ai' ? current?.agent_name + ' · AI' : names[m.role] }} ·
        {{ clock(m.created) }}</small
      >
      <div>{{ m.content }}</div>
      <small v-if="m.citations.length"
        >依据 ·
        {{
          m.citations
            .map((key) =>
              m.citation_versions?.[key] ? key + ' · v' + m.citation_versions[key] : key,
            )
            .join(' / ')
        }}</small
      >
    </article>
    <small v-if="current?.busy && !admin">{{ current.agent_name }}正在查询资料…</small>
  </div>
</template>
