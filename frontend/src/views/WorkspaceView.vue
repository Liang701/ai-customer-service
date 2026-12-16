<script setup lang="ts">
import { ref } from 'vue'
import ChatLayout from '../components/ChatLayout.vue'
const detail = ref(false)
</script>
<template>
  <ChatLayout>
    <template #actions="{ chat, action }">
      <el-button v-if="chat.status !== 'HUMAN_ACTIVE'" type="primary" @click="action('takeover')"
        >接管</el-button
      >
      <el-button class="summary-toggle" @click="detail = true">详情</el-button>
      <el-button v-if="chat.status !== 'AI_ACTIVE'" @click="action('resume')">恢复 AI</el-button>
    </template>
    <template #summary="{ chat }"
      ><div v-if="detail" class="veil detail-mask" @click="detail = false"></div>
      <aside :class="{ expanded: detail }" @keydown.esc="detail = false">
        <el-button class="summary-toggle" @click="detail = false">关闭详情</el-button>
        <h3>采购信息</h3>
        <p class="case-id" :title="chat.id">会话 · {{ chat.id.slice(0, 8) }}</p>
        <small>商品款号</small>
        <p>{{ chat.context.product_skus?.join('、') || '—' }}</p>
        <small>采购数量</small>
        <p>{{ chat.context.quantity ?? '—' }} {{ chat.context.unit }}</p>
        <small>已选颜色</small>
        <p>{{ chat.context.color || '—' }}</p>
        <small>定制要求</small>
        <p>{{ chat.context.customization || '—' }}</p>
        <small>期望到货</small>
        <p>{{ chat.context.expected_delivery || '—' }}</p>
        <RouterLink :to="{ path: '/admin/calls', query: { cid: chat.id } }"
          >本会话调用记录 ↗</RouterLink
        >
      </aside>
    </template></ChatLayout
  >
</template>
