<script setup lang="ts">
import {
  Present,
  ChatDotRound,
  Collection,
  Setting,
  SwitchButton,
  Monitor,
} from '@element-plus/icons-vue'
import { api, save } from '../api'
import '../console.scss'
async function logout() {
  try {
    await api('admin/logout', {})
  } finally {
    save('')
    sessionStorage.removeItem('selected')
    location.replace('/admin/login')
  }
}
</script>
<template>
  <div class="console">
    <div class="bar">
      <div class="brand"><Present /><b>青屿客服</b></div>
      <RouterLink to="/admin/conversations"><ChatDotRound />会话中心</RouterLink>
      <RouterLink to="/admin/knowledge"><Collection />业务资料</RouterLink>
      <RouterLink to="/admin/agent"><Setting />Agent 配置</RouterLink>
      <RouterLink to="/admin/calls"><Monitor />模型诊断</RouterLink>
      <button aria-label="退出登录" @click="logout"><SwitchButton /><span>退出</span></button>
    </div>
    <RouterView />
  </div>
</template>
