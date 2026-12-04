<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRoute } from 'vue-router'

const route = useRoute()

const navGroups = [
  {
    label: '求职准备',
    items: [
      { path: '/profile', title: '个人档案', icon: 'User' },
      { path: '/jobs', title: '岗位库', icon: 'Briefcase' },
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

const collapsed = ref(false)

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
      <span class="version-tag">v1.1.0</span>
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
