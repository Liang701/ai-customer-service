<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { api, warn } from '../api'

type Call = {
  request_id: string
  conversation_id: string
  created: number | null
  result: string
  scenario: string | null
  attempt: number
  duration_ms: number
  outcome: string | null
}
type Report = { items: Call[]; total: number; scenario: string | null; expires: number | null }
const scenarios: Record<string, string> = {
  timeout: '持续超时',
  empty: '持续空响应',
  timeout_once: '首次超时',
  empty_once: '首次空响应',
  normal: '正常响应',
}
const results: Record<string, string> = {
  timeout: '超时',
  empty: '空响应',
  success: '成功',
  configuration: '配置错误',
  provider_error: '模型异常',
  connection: '连接异常',
  unsupported_claim: '风险拦截',
  invalid_citation: '引用无效',
  upstream: '上游异常',
  invalid_format: '格式异常',
  format_or_configuration: '格式或配置错误',
}
const outcomes: Record<string, string> = {
  retry: '准备重试',
  sent: '已发送',
  discarded: '会话变更，已丢弃',
  stale: '资料已变更',
  interrupted: '已中断',
  fallback: '已降级',
  pending: '等待写回',
}
const route = useRoute(),
  router = useRouter()
const cid = computed(() => String(route.query.cid || ''))
const mode = ref('timeout_once'),
  errors = ref(false),
  page = ref(1),
  rid = ref(''),
  busy = ref(false)
const report = ref<Report>()
let seq = 0
async function load() {
  const id = ++seq
  const params = new URLSearchParams({
    page: String(page.value),
    errors_only: String(errors.value),
  })
  if (cid.value) params.set('conversation_id', cid.value)
  if (rid.value) params.set('request_id', rid.value)
  try {
    const data = await api<Report>('admin/calls?' + params)
    if (id === seq) report.value = data
  } catch (e) {
    if (id === seq) {
      report.value = undefined
      warn(e)
    }
  }
}
function filterRequest(id = '') {
  rid.value = id
  errors.value = false
  reset()
}
function reset() {
  page.value = 1
  void load()
}
watch(
  cid,
  () => {
    report.value = undefined
    rid.value = ''
    errors.value = false
    reset()
  },
  { immediate: true },
)
async function simulate(scenario: string | null) {
  busy.value = true
  try {
    await api('admin/conversations/' + cid.value + '/simulation', { scenario }, 'PUT')
    ElMessage.success(scenario ? '已安排下一条 AI 请求使用 Mock' : '已取消模拟')
    reset()
  } catch (e) {
    warn(e)
  } finally {
    busy.value = false
  }
}
function back() {
  sessionStorage.setItem('selected', cid.value)
  router.push('/admin/conversations')
}
</script>
<template>
  <main class="manage">
    <div class="heading">
      <div>
        <h1>模型诊断</h1>
        <p>按调用时间倒序展示，每次重试单独记录。仅显示内部标识和处理结果。</p>
      </div>
      <el-button @click="load">刷新记录</el-button>
    </div>
    <div v-if="cid" class="paper pad simulation">
      <h3>单次模拟 · {{ cid.slice(0, 8) }}<el-button link @click="back">返回会话</el-button></h3>
      <p>
        仅用于测试会话。下一条 AI 请求使用本地 Mock，最多尝试两次，不调用真实模型。5
        分钟内有效，接管或重启后取消。
      </p>
      <div class="controls">
        <el-select v-model="mode" aria-label="异常类型" style="width: 155px"
          ><el-option v-for="(label, key) in scenarios" :key="key" :value="key" :label="label"
        /></el-select>
        <el-button type="primary" :disabled="busy || !report" @click="simulate(mode)"
          >应用到下一条</el-button
        >
        <template v-if="report?.scenario && report.expires && report.expires * 1000 > Date.now()">
          <span
            >待触发 · {{ scenarios[report.scenario] }} ·
            {{ new Date(report.expires * 1000).toLocaleTimeString() }} 到期</span
          >
          <el-button :disabled="busy" @click="simulate(null)">取消模拟</el-button>
        </template>
      </div>
    </div>
    <p v-else class="ref">在会话中心打开「本会话调用记录」即可模拟超时、空响应或重试恢复。</p>
    <div class="paper pad">
      <div class="controls">
        <strong>{{ cid ? '当前会话' : '全部会话' }} · {{ report?.total ?? '—' }}</strong>
        <RouterLink v-if="cid" to="/admin/calls">查看全部</RouterLink>
        <el-switch v-model="errors" active-text="仅异常" @change="reset" />
        <el-button v-if="rid" @click="filterRequest()">清除请求筛选</el-button>
      </div>
      <div class="scroll">
        <table>
          <thead>
            <tr>
              <th>调用时间</th>
              <th>会话</th>
              <th>请求 ID</th>
              <th>来源</th>
              <th>尝试</th>
              <th>耗时</th>
              <th>结果</th>
              <th>处理</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in report?.items" :key="r.request_id + r.attempt">
              <td>
                {{
                  r.created
                    ? new Date(r.created * 1000).toLocaleString('zh-CN', { hour12: false })
                    : '历史记录'
                }}
              </td>
              <td>
                <RouterLink :to="{ path: '/admin/calls', query: { cid: r.conversation_id } }">{{
                  r.conversation_id.slice(0, 8)
                }}</RouterLink>
              </td>
              <td>
                <el-button
                  link
                  type="primary"
                  :title="r.request_id"
                  @click="filterRequest(r.request_id)"
                  >{{ r.request_id.slice(0, 10) }}</el-button
                >
              </td>
              <td>
                {{
                  r.scenario
                    ? 'Mock · ' + (scenarios[r.scenario] || '未知')
                    : r.created
                      ? '模型接口'
                      : '—'
                }}
              </td>
              <td>第 {{ r.attempt }} 次</td>
              <td>{{ r.duration_ms }} ms</td>
              <td>
                <el-tag :type="r.result === 'success' ? 'success' : 'warning'">{{
                  results[r.result] || r.result
                }}</el-tag>
              </td>
              <td>{{ r.outcome ? outcomes[r.outcome] : '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="empty" v-if="report?.total === 0">暂无匹配记录</div>
      <el-pagination
        v-if="report && report.total > 20"
        layout="prev,pager,next"
        :total="report.total"
        :page-size="20"
        v-model:current-page="page"
        @current-change="load"
      />
    </div>
  </main>
</template>
<style scoped>
.simulation {
  margin-bottom: 20px;
}
.controls {
  display: flex;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
  font-size: 14px;
}
.simulation .controls {
  margin-top: 16px;
}
.scroll {
  overflow: auto;
  margin-top: 20px;
}
table {
  border-collapse: collapse;
  width: 100%;
  font-size: 14px;
  text-align: left;
  white-space: nowrap;
}
th,
td {
  padding: 14px 10px;
  border-bottom: 1px solid var(--line);
}
th {
  background: #f2f7f6;
  color: #426560;
  font-weight: 500;
}
a {
  color: #08786a;
}
</style>
