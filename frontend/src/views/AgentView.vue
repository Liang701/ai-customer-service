<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { Delete, Plus, UserFilled } from '@element-plus/icons-vue'
import { api, warn } from '../api'
import { useUnsaved } from '../composables/useUnsaved'
type Profile = {
  version: number
  name: string
  role: string
  welcome: string
  reply_prefix: string
  system_prompt: string
  reply_rules: string[]
}
const form = ref<Profile>(),
  initial = ref(''),
  busy = ref(false),
  loading = ref(false)
const dirty = computed(() => !!form.value && JSON.stringify(form.value) !== initial.value)
useUnsaved(dirty)
function apply(profile: Profile) {
  form.value = profile
  initial.value = JSON.stringify(profile)
}
async function load() {
  if (loading.value) return
  loading.value = true
  try {
    apply(await api<Profile>('admin/agent'))
  } catch (e) {
    warn(e)
  } finally {
    loading.value = false
  }
}
onMounted(load)
async function save() {
  if (!form.value || busy.value) return
  const { version, ...values } = form.value
  if (
    [values.name, values.role, values.system_prompt, ...values.reply_rules].some((s) => !s.trim())
  )
    return ElMessage.warning('请补全内容或移除空白规则')
  busy.value = true
  try {
    apply(await api<Profile>('admin/agent', { ...values, expected_version: version }, 'PUT'))
    ElMessage.success('已保存，新会话将采用此配置')
  } catch (e) {
    warn(e)
  } finally {
    busy.value = false
  }
}
async function resetToSeed() {
  if (!window.confirm('恢复项目初始化配置？当前配置会保留为历史版本。')) return
  if (busy.value || loading.value) return
  busy.value = true
  try {
    apply(await api<Profile>('admin/agent/reset', {}))
    ElMessage.success('已恢复项目初始化配置')
  } catch (e) {
    warn(e)
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <div class="manage">
    <div class="heading">
      <div>
        <h1>Agent 配置</h1>
        <p>设置 AI 客服的身份、服务范围和回复方式。</p>
      </div>
      <div>
        <el-button :loading="loading" :disabled="busy" @click="load">重新加载</el-button
        ><el-button :loading="busy" :disabled="loading" @click="resetToSeed"
          >恢复初始配置</el-button
        ><el-button :disabled="!dirty" @click="apply(JSON.parse(initial))">撤销修改</el-button
        ><el-button
          type="primary"
          :loading="busy"
          :disabled="!dirty || loading"
          @click="save"
          >保存为新版本</el-button
        >
      </div>
    </div>
    <div v-if="form" class="agent-grid">
      <div class="paper pad">
        <h3>
          基本信息 <el-tag type="info">当前 v{{ form.version }}</el-tag>
        </h3>
        <div class="pair">
          <label>客服名称<el-input v-model="form.name" maxlength="40" /></label
          ><label>客服角色<el-input v-model="form.role" maxlength="100" /></label>
        </div>
        <label
          >首次欢迎语<el-input
            v-model="form.welcome"
            maxlength="160"
            placeholder="留空使用默认欢迎语"
        /></label>
        <label
          >回复前缀<el-input v-model="form.reply_prefix" maxlength="40" placeholder="例如：你好，"
        /></label>
        <label
          >系统提示词<el-input
            v-model="form.system_prompt"
            type="textarea"
            :rows="5"
            maxlength="4000"
            show-word-limit
        /></label>
        <h3>回复规则</h3>
        <div v-for="(_, i) in form.reply_rules" :key="i" class="rule">
          <b>{{ i + 1 }}</b><el-input
            v-model="form.reply_rules[i]"
            type="textarea"
            autosize
            maxlength="4000"
            :aria-label="'规则' + (i + 1)"
          /><el-button
            :icon="Delete"
            text
            aria-label="删除规则"
            @click="form.reply_rules.splice(i, 1)"
          />
        </div>
        <el-button
          :icon="Plus"
          text
          type="primary"
          :disabled="form.reply_rules.length >= 30"
          @click="form.reply_rules.push('')"
          >添加规则</el-button
        >
      </div>
      <div class="paper pad preview">
        <h3>身份预览</h3>
        <div class="persona">
          <UserFilled /><strong>{{ form.name }}</strong>
          <p>{{ form.role }}</p>
        </div>
        <p>{{ form.welcome || '您好，我是' + form.name }}</p>
        <p>前缀示例 · {{ form.reply_prefix }}请问需要什么商品？</p>
        <p class="ref">
          Mock 使用固定模板，支持欢迎语、前缀和部分问候规则。自定义语义和风格请用真实模型验收。
        </p>
        <p>保存后仅对新会话生效。进行中的会话保留原来的身份与规则。</p>
        <p>修改配置不会改变商品、规则或常见问答。预览不调用模型。</p>
      </div>
    </div>
  </div>
</template>
