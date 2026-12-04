<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

const route = useRoute()
const router = useRouter()

type Role = 'candidate' | 'interviewer'
const role = ref<Role>(
  localStorage.getItem('app-role') === 'interviewer' ? 'interviewer' : 'candidate'
)

function switchRole(next: Role) {
  role.value = next
  localStorage.setItem('app-role', next)
  // 切换空间后跳到对应首页
  if (next === 'interviewer' && route.path !== '/interviewer-space') {
    router.push('/interviewer-space')
  } else if (next === 'candidate' && route.path === '/interviewer-space') {
    router.push('/profile')
  }
}

const candidateGroups = [
  {
    label: '求职准备',
    items: [
      { path: '/profile', title: '个人档案', icon: 'User' },
      { path: '/jobs', title: '岗位库', icon: 'Briefcase' },
      { path: '/job-radar', title: '岗位雷达', icon: 'Aim' },
      { path: '/analysis', title: '匹配分析', icon: 'DataAnalysis' },
      { path: '/resume', title: '简历定制', icon: 'Document' },
    ],
  },
  {
    label: '投递管理',
    items: [
      { path: '/applications', title: '投递记录', icon: 'Promotion' },
      { path: '/workspace', title: '求职工作台', icon: 'DataBoard' },
    ],
  },
  {
    label: '面试训练',
    items: [
      { path: '/interview', title: '面试题库', icon: 'EditPen' },
      { path: '/mock-interview', title: '模拟面试', icon: 'Microphone' },
      { path: '/live-assist', title: '实时提词器', icon: 'MagicStick' },
    ],
  },
  {
    label: '知识与工具',
    items: [
      { path: '/library', title: '参考资料库', icon: 'Collection' },
      { path: '/agent', title: '智能助手', icon: 'ChatDotRound' },
    ],
  },
]

const interviewerGroups = [
  {
    label: '面试官空间',
    items: [
      { path: '/interviewer-space', title: '面试官工作台', icon: 'Suitcase' },
      { path: '/interview', title: '题库管理', icon: 'EditPen' },
      { path: '/live-assist', title: '实时提词器', icon: 'MagicStick' },
    ],
  },
]

const navGroups = computed(() =>
  role.value === 'interviewer' ? interviewerGroups : candidateGroups
)

const collapsed = ref(false)

// 刷新时若停留在另一空间的专属页，跳回本空间首页
if (role.value === 'candidate' && route.path === '/interviewer-space') {
  router.replace('/profile')
}

onMounted(() => {
  collapsed.value = localStorage.getItem('sidebar-collapsed') === '1'
})

function toggleCollapse() {
  collapsed.value = !collapsed.value
  localStorage.setItem('sidebar-collapsed', collapsed.value ? '1' : '0')
}
</script>

<template>
  <div class="sidebar" :class="{ collapsed }">
    <div class="sidebar-logo">
      <div class="logo-mark">
        <el-icon><Aim /></el-icon>
      </div>
      <span class="logo-text">智能求职 Agent</span>
    </div>
    <!-- 双空间身份切换 -->
    <div class="role-switch" :class="{ collapsed }">
      <button
        class="role-btn"
        :class="{ active: role === 'candidate' }"
        title="候选人空间"
        @click="switchRole('candidate')"
      >
        <el-icon><User /></el-icon>
        <span v-if="!collapsed">候选人</span>
      </button>
      <button
        class="role-btn"
        :class="{ active: role === 'interviewer' }"
        title="面试官空间"
        @click="switchRole('interviewer')"
      >
        <el-icon><Suitcase /></el-icon>
        <span v-if="!collapsed">面试官</span>
      </button>
    </div>
    <nav class="sidebar-nav">
      <div v-for="group in navGroups" :key="group.label">
        <div class="nav-group-label">{{ group.label }}</div>
        <router-link
          v-for="item in group.items"
          :key="item.path"
          :to="item.path"
          class="nav-item"
          :class="{ active: route.path === item.path }"
          :title="collapsed ? item.title : undefined"
        >
          <el-icon><component :is="item.icon" /></el-icon>
          <span v-if="!collapsed">{{ item.title }}</span>
        </router-link>
      </div>
    </nav>
    <div class="sidebar-footer">
      <span class="version-tag">v1.2.0</span>
      <button class="collapse-btn" :title="collapsed ? '展开侧栏' : '收起侧栏'" @click="toggleCollapse">
        <el-icon :size="15">
          <Expand v-if="collapsed" />
          <Fold v-else />
        </el-icon>
      </button>
    </div>
  </div>
  <main class="main-content">
    <router-view />
  </main>
</template>
