import { createApp } from 'vue'
import { router } from './router'
import {
  ElButton,
  ElInput,
  ElSelect,
  ElOption,
  ElDrawer,
  ElPagination,
  ElSwitch,
  ElTag,
  ElInputTag,
} from 'element-plus'
import 'element-plus/dist/index.css'
import './style.scss'
import App from './App.vue'

const app = createApp(App).use(router)
for (const component of [
  ElButton,
  ElInput,
  ElSelect,
  ElOption,
  ElDrawer,
  ElPagination,
  ElSwitch,
  ElTag,
  ElInputTag,
])
  app.use(component)
app.mount('#app')
