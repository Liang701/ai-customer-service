import { api } from './api'
export const kinds = {
  products: '商品',
  policies: '业务规则',
  faqs: '常见问答',
  company: '公司资料',
}
export type Kind = keyof typeof kinds
export type Content = { [key: string]: string | string[] }
export type Row = {
  key: string
  kind: Kind
  version: number
  status: 'active' | 'disabled' | 'stale'
  content: Content
  active: boolean
  referenced_by: string[]
  reference_versions: Record<string, number>
}
export type Page = { total: number; items: Row[]; counts: Partial<Record<Kind, number>> }
export const statuses = { active: '启用', disabled: '已停用', stale: '引用失效' }
export const title = (row: Row) =>
  String(row.content.name || row.content.title || row.content.question)
export const fields: Record<Kind, Record<string, string>> = {
  products: {
    name: '商品名称',
    category: '分类',
    spec: '规格',
    material: '材质',
    customization: '定制工艺',
    packing: '装箱量',
    description: '商品描述',
  },
  company: { name: '公司名称', business: '业务简介' },
  policies: { title: '规则标题', content: '规则内容' },
  faqs: { question: '问题', answer: '答案' },
}
export async function sources() {
  const list: Row[] = []
  for (const kind of ['products', 'policies']) {
    for (let page = 1; ; page++) {
      const result = await api<Page>(
        'admin/knowledge?status=active&page_size=100&kind=' + kind + '&page=' + page,
      )
      list.push(...result.items)
      if (result.total <= page * 100) break
    }
  }
  return list
}
