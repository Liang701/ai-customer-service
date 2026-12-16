<script setup lang="ts">
import { ref, watch, computed, onUnmounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Search } from '@element-plus/icons-vue'
import { api, warn } from '../api'
import { kinds, title, statuses, type Kind, type Page, type Row } from '../catalog'
import KnowledgeEditor from '../components/KnowledgeEditor.vue'
const kind = ref<Kind>('products'),
  q = ref(''),
  status = ref(''),
  page = ref(1)
const data = ref<Page>({ total: 0, items: [], counts: {} }),
  busy = ref(false)
const editor = ref<InstanceType<typeof KnowledgeEditor>>()
const canAdd = computed(() => kind.value !== 'company' || !data.value.counts.company)
let sequence = 0,
  timer: number
async function load() {
  const n = ++sequence
  busy.value = true
  try {
    const params = new URLSearchParams({ kind: kind.value, page: String(page.value), q: q.value })
    if (status.value) params.set('status', status.value)
    const result = await api<Page>('admin/knowledge?' + params)
    if (n !== sequence) return
    data.value = result
    if (!result.items.length && page.value > 1) {
      page.value = 1
      await load()
    }
  } catch (e) {
    warn(e)
  } finally {
    if (n === sequence) busy.value = false
  }
}
watch(
  [kind, q, status],
  () => {
    page.value = 1
    sequence++
    busy.value = true
    clearTimeout(timer)
    timer = window.setTimeout(load, 180)
  },
  { immediate: true },
)
onUnmounted(() => clearTimeout(timer))
function change(k: Kind) {
  kind.value = k
  status.value = ''
  q.value = ''
}
function impact(row: Row) {
  return row.referenced_by.length
    ? '关联问答 ' + row.referenced_by.join('、') + ' 将暂停用于回答。'
    : ''
}
async function operate(row: Row, remove = false) {
  try {
    const action = remove ? '删除' : row.active ? '停用' : '启用'
    await ElMessageBox.confirm(
      action + '「' + title(row) + '」？' + impact(row) + (remove ? '删除后无法在页面恢复。' : ''),
      '确认' + action,
      { confirmButtonText: action, cancelButtonText: '取消', type: 'warning' },
    )
    const path = 'admin/knowledge/' + row.key
    if (remove) await api(path + '?expected_version=' + row.version, undefined, 'DELETE')
    else
      await api(
        path,
        {
          key: row.key,
          kind: row.kind,
          content: row.content,
          reference_versions: row.reference_versions,
          expected_version: row.version,
          active: !row.active,
        },
        'PUT',
      )
    ElMessage.success('已' + action)
    await load()
  } catch (e) {
    if (e instanceof Error) {
      warn(e)
      await load()
    }
  }
}
function references(row: Row) {
  change('faqs')
  q.value = row.key
}
</script>
<template>
  <div class="manage">
    <div class="heading">
      <div>
        <h1>业务资料</h1>
        <p>管理客服回答时可使用的资料。保存后，下一轮咨询即生效。</p>
      </div>
      <el-button
        v-if="canAdd"
        type="primary"
        :icon="Plus"
        :disabled="busy"
        @click="editor?.open(kind)"
        >新增{{ kinds[kind] }}</el-button
      >
    </div>
    <div class="paper">
      <div class="tabs">
        <button
          v-for="(name, k) in kinds"
          :key="k"
          :class="{ selected: k === kind }"
          @click="change(k)"
        >
          {{ name }} <small>{{ data.counts[k] || 0 }}</small>
        </button>
      </div>
      <div class="tools">
        <el-input
          v-model="q"
          clearable
          :prefix-icon="Search"
          placeholder="搜索编号、标题或内容"
        /><el-select v-model="status" placeholder="全部状态" clearable
          ><el-option v-for="(label, key) in statuses" :key="key" :label="label" :value="key"
        /></el-select>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>编号</th>
              <th>{{ kinds[kind] }}</th>
              <th>版本</th>
              <th>状态</th>
              <th>被引用</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody v-if="!busy">
            <tr v-for="row in data.items" :key="row.key">
              <td>
                <code>{{ row.key }}</code>
              </td>
              <td>
                <strong>{{ title(row) }}</strong
                ><small>{{
                  row.content.spec ||
                  row.content.business ||
                  row.content.content ||
                  row.content.answer
                }}</small>
              </td>
              <td>v{{ row.version }}</td>
              <td>
                <el-tag
                  :type="row.status === 'stale' ? 'warning' : row.active ? 'success' : 'info'"
                  >{{ statuses[row.status] }}</el-tag
                >
              </td>
              <td>
                <button
                  v-if="row.referenced_by.length"
                  class="link"
                  :title="row.referenced_by.join('、')"
                  @click="references(row)"
                >
                  {{ row.referenced_by.length }} 条</button
                ><span v-else>—</span>
              </td>
              <td>
                <button class="link" @click="editor?.open(kind, row)">编辑</button>
                <button v-if="row.status !== 'stale'" class="link" @click="operate(row)">
                  {{ row.active ? '停用' : '启用' }}
                </button>
                <button class="link danger" @click="operate(row, true)">删除</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-if="busy || !data.items.length" class="empty">
        {{ busy ? '正在加载…' : '没有匹配的资料' }}
      </div>
      <div class="pages">
        <span>共 {{ data.total }} 条</span
        ><el-pagination
          v-model:current-page="page"
          layout="prev,pager,next"
          :total="data.total"
          :page-size="10"
          @current-change="load"
        />
      </div>
    </div>
    <KnowledgeEditor ref="editor" @saved="load" />
  </div>
</template>
