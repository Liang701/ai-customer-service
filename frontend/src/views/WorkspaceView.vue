<script setup lang="ts">
import { ref } from 'vue'
import ChatLayout from '../components/ChatLayout.vue'
const detail = ref(false)
function locate(id: number) {
  detail.value = false
  const target = document.getElementById('msg-' + id)
  target?.scrollIntoView({ block: 'center', behavior: 'smooth' })
  target?.animate([{ background: '#ffe1a3' }, { background: 'transparent' }], { duration: 2400 })
}
const fields = {
  product_skus: '当前款号',

  customization: '定制要求',
  expected_delivery: '期望到货',
} as const
</script>
<template>
  <ChatLayout>
    <template #actions="{ chat, action }">
      <el-button
        v-if="!chat.customer_deleted_at && chat.status !== 'HUMAN_ACTIVE'"
        type="primary"
        @click="action('takeover')"
        >接管</el-button
      >
      <el-button class="summary-toggle" @click="detail = true">详情</el-button>
      <el-button
        v-if="!chat.customer_deleted_at && chat.status !== 'AI_ACTIVE'"
        @click="action('resume')"
        >恢复 AI</el-button
      >
    </template>
    <template #summary="{ chat }"
      ><div v-if="detail" class="veil detail-mask" @click="detail = false"></div>
      <aside :class="{ expanded: detail }" @keydown.esc="detail = false">
        <el-button class="summary-toggle" @click="detail = false">关闭详情</el-button>
        <h3>采购信息</h3>
        <p class="case-id" :title="chat.id">会话 · {{ chat.id.slice(0, 8) }}</p>
        <div v-if="chat.customer_deleted_at" class="alert">客户已删除 · 仅供回看</div>
        <small>Agent v{{ chat.agent_version }} · {{ chat.agent_name }}</small>
        <div class="proposal" v-if="chat.change">
          <b>{{
            chat.change.choices.length ? '待确认 · 未计入合计' : '最近变更 · ' + chat.change.action
          }}</b>
          <div>
            {{ chat.change.sku }} · {{ chat.change.color || '颜色待确认' }}
            {{ chat.change.quantity }} {{ chat.change.unit }}
          </div>
          <button @click="locate(chat.change.source)">客户消息 #{{ chat.change.source }} ↗</button>
          <button v-if="chat.change.confirmation" @click="locate(chat.change.confirmation)">
            确认 #{{ chat.change.confirmation }} ↗
          </button>
        </div>
        <div v-if="chat.clarification" class="alert">{{ chat.clarification }}</div>
        <h4>采购明细</h4>
        <small v-if="!chat.items?.length">暂无可分配的数量</small>
        <div
          class="line"
          v-for="line in chat.items"
          :key="line.source + line.sku + (line.color || '')"
        >
          <b>{{ line.sku }} · {{ line.color || '颜色待确认' }}</b>
          <div>{{ line.quantity }} {{ line.unit }}</div>
          <small v-if="line.calculation !== String(line.quantity)">{{ line.calculation }}</small>
          <button
            v-if="line.color && line.color_source && line.color_source !== line.source"
            @click="locate(line.color_source)"
          >
            颜色 #{{ line.color_source }} ↗
          </button>
          <button @click="locate(line.source)">客户消息 #{{ line.source }} ↗</button>
          <button v-if="line.confirmation" @click="locate(line.confirmation)">
            确认 #{{ line.confirmation }} ↗
          </button>
        </div>
        <div v-for="(total, unit) in chat.totals" :key="unit" class="total">
          整单合计
          {{
            chat.items
              ?.filter((i) => i.unit === unit)
              .map((i) => i.quantity)
              .join(' + ')
          }}
          = {{ total }} {{ unit }}
        </div>

        <h4>当前咨询 · 自动提取</h4>
        <template v-for="sku in chat.context.product_skus" :key="sku">
          <div class="subtotal" v-if="chat.items?.some((i) => i.sku === sku)">
            <b>{{ sku }} 小计</b>
            <div
              v-for="unit in new Set(chat.items.filter((i) => i.sku === sku).map((i) => i.unit))"
              :key="unit"
            >
              {{
                chat.items
                  .filter((i) => i.sku === sku && i.unit === unit)
                  .reduce((n, i) => n + i.quantity, 0)
              }}
              {{ unit }}
            </div>
            <button
              v-for="item in chat.items.filter((i) => i.sku === sku)"
              :key="item.source + (item.color || '')"
              @click="locate(item.source)"
            >
              {{ item.color || '颜色待确认' }} {{ item.quantity }} {{ item.unit }} · #{{
                item.source
              }}
              ↗
            </button>
          </div>
        </template>
        <div class="datum" v-for="(name, key) in fields" :key="key">
          <small>{{ name }}</small>
          <span
            >{{
              key === 'product_skus'
                ? chat.context.product_skus?.join('、') || '—'
                : (chat.context[key] ?? '—')
            }}
          </span>
          <button v-if="chat.sources?.[key]" @click="locate(chat.sources[key])">
            #{{ chat.sources[key] }} ↗
          </button>
        </div>
        <p class="case-id">点击编号核对客户原话。数量按单位汇总，报价与交期需人工核实。</p>
        <RouterLink :to="{ path: '/admin/calls', query: { cid: chat.id } }"
          >本会话调用记录 ↗</RouterLink
        >
      </aside>
    </template></ChatLayout
  >
</template>

<style scoped>
.proposal,
.subtotal {
  margin: 12px 0;
  padding: 12px;
  background: #ecf6f4;
  border-radius: 10px;
  line-height: 1.7;
  font-size: 14px;
}
.proposal {
  border-left: 3px solid #148674;
}
.proposal:has(+ .alert) {
  background: #fff6e5;
  border-color: #d68923;
}
.subtotal b {
  float: left;
  margin-right: 12px;
}
.subtotal button,
.proposal button {
  display: block;
}
</style>
