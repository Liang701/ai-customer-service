<script setup lang="ts">
import ChatLayout from '../components/ChatLayout.vue'
import { Service } from '@element-plus/icons-vue'
</script>
<template>
  <ChatLayout>
    <template #actions="{ chat, action }">
      <el-button v-if="chat.status === 'AI_ACTIVE'" :icon="Service" @click="action('handoff')"
        >转人工</el-button
      >
    </template>
  </ChatLayout>
</template>
