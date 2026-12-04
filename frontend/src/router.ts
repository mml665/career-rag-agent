import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  { path: '/', redirect: '/profile' },
  { path: '/profile', name: 'profile', component: () => import('@/views/ProfileView.vue'), meta: { title: '个人档案', icon: 'User' } },
  { path: '/jobs', name: 'jobs', component: () => import('@/views/JobsView.vue'), meta: { title: '岗位库', icon: 'Briefcase' } },
  { path: '/analysis', name: 'analysis', component: () => import('@/views/AnalysisView.vue'), meta: { title: '匹配分析', icon: 'DataAnalysis' } },
  { path: '/resume', name: 'resume', component: () => import('@/views/ResumeView.vue'), meta: { title: '简历定制', icon: 'Document' } },
  { path: '/applications', name: 'applications', component: () => import('@/views/ApplicationsView.vue'), meta: { title: '投递记录', icon: 'Promotion' } },
  { path: '/interview', name: 'interview', component: () => import('@/views/InterviewView.vue'), meta: { title: '面试题库', icon: 'EditPen' } },
  { path: '/mock-interview', name: 'mock-interview', component: () => import('@/views/MockInterviewView.vue'), meta: { title: '模拟面试', icon: 'Microphone' } },
  { path: '/live-assist', name: 'live-assist', component: () => import('@/views/LiveAssistView.vue'), meta: { title: '实时提词器', icon: 'MagicStick' } },
  { path: '/workspace', name: 'workspace', component: () => import('@/views/WorkspaceView.vue'), meta: { title: '求职工作台', icon: 'DataBoard' } },
  { path: '/job-radar', name: 'job-radar', component: () => import('@/views/JobRadarView.vue'), meta: { title: '岗位雷达', icon: 'Aim' } },
  { path: '/interviewer-space', name: 'interviewer-space', component: () => import('@/views/InterviewerSpaceView.vue'), meta: { title: '面试官工作台', icon: 'Suitcase' } },
  { path: '/library', name: 'library', component: () => import('@/views/LibraryView.vue'), meta: { title: '参考资料库', icon: 'Collection' } },
  { path: '/agent', name: 'agent', component: () => import('@/views/AgentView.vue'), meta: { title: '智能助手', icon: 'ChatDotRound' } },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

router.beforeEach((to) => {
  document.title = `${to.meta.title || '智能求职'} - 智能选岗及简历定制 Agent`
})

export default router
