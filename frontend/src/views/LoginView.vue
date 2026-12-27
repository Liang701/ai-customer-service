<script setup lang="ts">
import { ref } from 'vue'
import { Present } from '@element-plus/icons-vue'
import { api, save, warn } from '../api'
const username = ref('admin'),
  password = ref('')
async function signIn() {
  try {
    save(
      (
        await api<{ token: string }>('admin/login', {
          username: username.value,
          password: password.value,
        })
      ).token,
    )
    const next = new URLSearchParams(location.search).get('next')
    location.replace(
      next && /^\/admin\/(agent|knowledge|calls)$/.test(next) ? next : '/admin/conversations',
    )
  } catch (e) {
    warn(e)
  }
}
</script>
<template>
  <main class="login">
    <form @submit.prevent="signIn">
      <i class="mark"><Present /></i>
      <h2>青屿客服工作台</h2>
      <label>客服账号<el-input v-model="username" autocomplete="username" /></label>
      <label
        >密码<el-input
          type="password"
          v-model="password"
          show-password
          autocomplete="current-password"
      /></label>
      <el-button type="primary" native-type="submit">登录工作台</el-button>
      <a href="/chat">返回客户咨询</a>
    </form>
  </main>
</template>
