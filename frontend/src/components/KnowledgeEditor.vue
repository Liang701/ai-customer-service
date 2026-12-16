<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api, ApiError, warn } from '../api'
import { useUnsaved } from '../composables/useUnsaved'
import { sources, fields, title, kinds, type Kind, type Row, type Content } from '../catalog'
const emit = defineEmits<{ saved: [] }>()
const show = ref(false),
  busy = ref(false),
  kind = ref<Kind>('products'),
  old = ref<Row>(),
  key = ref(''),
  draft = ref<Record<string, string>>({})
const colors = ref<string[]>([]),
  refs = ref<string[]>([]),
  options = ref<Row[]>([]),
  active = ref(true)
const latest = ref(''),
  snapshot = ref(''),
  checked = ref(false)
const values = computed(() =>
  JSON.stringify([key.value, draft.value, colors.value, refs.value, active.value]),
)
const leave = useUnsaved(computed(() => show.value && snapshot.value !== values.value))
const invalidRefs = computed(() =>
  refs.value.filter((id) => !options.value.some((x) => x.key === id)),
)
const stale = computed(
  () =>
    old.value?.kind === 'faqs' &&
    refs.value.some(
      (id) =>
        old.value?.content.references?.includes(id) &&
        old.value?.reference_versions[id] !== options.value.find((x) => x.key === id)?.version,
    ),
)
async function open(k: Kind, row?: Row) {
  kind.value = k
  old.value = row
  active.value = row?.active ?? true
  key.value = row?.key ?? (k === 'company' ? 'company' : '')
  draft.value = Object.fromEntries(
    Object.keys(fields[k]).map((f) => [f, String(row?.content[f] || '')]),
  )
  colors.value = [...((row?.content.colors as string[]) || [])]
  refs.value = [...((row?.content.references as string[]) || [])]
  latest.value = ''
  checked.value = false
  options.value = []
  try {
    if (k === 'faqs') options.value = await sources()
  } catch (e) {
    warn(e)
    return
  }
  snapshot.value = values.value
  show.value = true
}
defineExpose({ open })
function close(done: () => void) {
  if (!busy.value && leave()) done()
}
async function save() {
  if (busy.value) return
  if (!/^[a-zA-Z][a-zA-Z0-9_-]{0,39}$/.test(key.value))
    return ElMessage.warning('编号以字母开头，支持数字、下划线与短横线，最多 40 位')
  if (Object.entries(draft.value).some(([f, v]) => f !== 'description' && !v.trim()))
    return ElMessage.warning('请填写必填项')
  const content: Content = { ...draft.value }
  if (kind.value === 'products') {
    const set = [...new Set(colors.value.map((c) => c.trim()).filter(Boolean))]
    if (!set.length) return ElMessage.warning('请添加颜色，输入后按回车')
    content.sku = key.value
    content.colors = set
  } else if (kind.value !== 'company') content.id = key.value
  const versions: Record<string, number> = {}
  if (kind.value === 'faqs') {
    if (invalidRefs.value.length) return ElMessage.warning('请移除不可用的引用')
    if (stale.value && !checked.value) return ElMessage.warning('请核对最新资料和答案后确认')
    content.references = refs.value
    for (const opt of options.value)
      if (refs.value.includes(opt.key)) versions[opt.key] = opt.version
  }
  busy.value = true
  const url = 'admin/knowledge' + (old.value ? '/' + key.value : '')
  try {
    await api(
      url,
      {
        key: key.value,
        kind: kind.value,
        content,
        reference_versions: versions,
        active: active.value,
        expected_version: old.value?.version,
      },
      old.value ? 'PUT' : 'POST',
    )
    show.value = false
    emit('saved')
    ElMessage.success('资料已保存')
  } catch (e) {
    warn(e)
    if (e instanceof ApiError && e.status === 409 && old.value) {
      try {
        const now = await api<Row>(url)
        latest.value = JSON.stringify(now.content, null, 2)
        if (kind.value === 'faqs') {
          options.value = await sources()
          checked.value = false
        }
      } catch {
        latest.value = '该资料已不可用'
      }
    }
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <el-drawer
    v-model="show"
    class="editor"
    :title="(old ? '编辑' : '新增') + kinds[kind]"
    size="min(530px,100vw)"
    :before-close="close"
    destroy-on-close
  >
    <div v-if="latest" class="alert">
      服务器最新内容，当前草稿已保留。请复制草稿后重新打开编辑。
      <pre>{{ latest }}</pre>
    </div>
    <div v-if="old?.referenced_by.length" class="alert">
      保存会使 {{ old.referenced_by.join('、') }} 暂停参与回答，请随后核对相关问答。
    </div>
    <label
      >编号
      <el-input
        v-model.trim="key"
        :disabled="!!old || kind === 'company'"
        maxlength="40"
        placeholder="保存后不可修改"
    /></label>
    <label v-for="(label, f) in fields[kind]" :key="f"
      >{{ label }}{{ f === 'description' ? '（可选）' : '' }}
      <el-input
        v-model="draft[f]"
        :type="['content', 'answer', 'business', 'description'].includes(f) ? 'textarea' : 'text'"
        :rows="4"
        :aria-label="label"
        maxlength="4000"
    /></label>
    <label v-if="kind === 'products'"
      >可选颜色<el-input-tag v-model="colors" placeholder="输入颜色后按回车" :max="50"
    /></label>
    <template v-if="kind === 'faqs'">
      <label
        >引用商品或规则<el-select
          v-model="refs"
          multiple
          filterable
          clearable
          placeholder="搜索编号或名称"
          @change="checked = false"
          ><el-option
            v-for="r in options"
            :key="r.key"
            :value="r.key"
            :label="r.key + ' · ' + title(r)" /></el-select
      ></label>
      <div v-if="invalidRefs.length" class="alert">
        已停用或删除，请移除 {{ invalidRefs.join('、') }}
      </div>
      <div v-for="r in options.filter((x) => refs.includes(x.key))" :key="r.key" class="ref">
        <b>{{ r.key }} · {{ title(r) }} · v{{ r.version }}</b>
        <p>
          {{
            r.content.content ||
            [
              r.content.spec,
              r.content.material,
              r.content.colors,
              r.content.customization,
              r.content.packing,
              r.content.description,
            ].join(' / ')
          }}
        </p>
      </div>
      <label v-if="stale" class="alert"
        ><input v-model="checked" type="checkbox" /> 已核对引用资料并更新答案</label
      >
    </template>
    <div>启用资料 <el-switch v-model="active" /></div>
    <template #footer
      ><el-button @click="close(() => (show = false))">取消</el-button
      ><el-button type="primary" :loading="busy" @click="save">保存资料</el-button></template
    >
  </el-drawer>
</template>
