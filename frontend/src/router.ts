import { createRouter, createWebHistory } from 'vue-router'
import { token } from './api'
import ConsoleLayout from './components/ConsoleLayout.vue'
export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/chat', component: () => import('./views/ChatView.vue') },
    { path: '/admin/login', component: () => import('./views/LoginView.vue') },
    {
      path: '/admin',
      component: ConsoleLayout,
      children: [
        { path: '', redirect: '/admin/conversations' },
        { path: 'conversations', component: () => import('./views/WorkspaceView.vue') },
        { path: 'calls', component: () => import('./views/CallsView.vue') },
        { path: 'agent', component: () => import('./views/AgentView.vue') },
        { path: 'knowledge', component: () => import('./views/KnowledgeView.vue') },
      ],
    },
    { path: '/:pathMatch(.*)*', redirect: '/chat' },
  ],
})
router.beforeEach((to) => {
  if (to.path === '/admin/login') return token() ? '/admin/conversations' : true
  if (to.path.startsWith('/admin/') && !token())
    return { path: '/admin/login', query: { next: to.fullPath } }
})
