<script setup lang="ts">
import LoginView from './views/LoginView.vue'
import WorkspaceView from './views/WorkspaceView.vue'
import ChatView from './views/ChatView.vue'
import { admin, token } from './api'
</script>
<template>
  <ChatView v-if="!admin" /><LoginView v-else-if="!token()" /><WorkspaceView v-else />
</template>
