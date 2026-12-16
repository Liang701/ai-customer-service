import { createApp } from 'vue'
import { ElButton, ElInput } from 'element-plus'
import 'element-plus/dist/index.css'
import './style.scss'
import App from './App.vue'

createApp(App).use(ElButton).use(ElInput).mount('#app')
