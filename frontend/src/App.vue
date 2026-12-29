<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '@/stores/auth'

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()

const activePath = computed(() => route.path)

function handleLogout() {
  authStore.logout()
  ElMessage.success('已退出登录')
  router.push('/login')
}
</script>

<template>
  <div class="app-shell">
    <header class="app-header">
      <div class="header-inner">
        <router-link to="/" class="brand">
          <span class="brand-badge">ER</span>
          <span class="brand-text">ExamRush · 期末冲刺刷题系统</span>
        </router-link>

        <div class="header-right">
          <el-menu
            :default-active="activePath"
            mode="horizontal"
            :ellipsis="false"
            router
            class="nav-menu"
          >
            <el-menu-item index="/">系统概览</el-menu-item>
            <el-menu-item index="/practice">刷题中心</el-menu-item>
            <el-menu-item index="/community">社区资料</el-menu-item>
            <el-menu-item index="/ai">AI 刷题助手</el-menu-item>
            <el-menu-item index="/stats">学习统计</el-menu-item>
            <el-menu-item v-if="authStore.isAdmin" index="/admin">管理后台</el-menu-item>
          </el-menu>

          <div class="user-area">
            <template v-if="authStore.isLoggedIn">
              <span class="user-name">{{ authStore.user.nickname || authStore.user.username }}</span>
              <el-tag :type="authStore.isAdmin ? 'warning' : 'info'" size="small" effect="light">
                {{ authStore.isAdmin ? '管理员' : '学生' }}
              </el-tag>
              <el-button link type="danger" size="small" @click="handleLogout">退出</el-button>
            </template>
            <el-button v-else type="primary" size="small" @click="router.push('/login')">
              登录 / 注册
            </el-button>
          </div>
        </div>
      </div>
    </header>

    <main class="app-main">
      <router-view />
    </main>
  </div>
</template>

<style scoped>
.app-shell {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}

.app-header {
  background: var(--er-card);
  border-bottom: 1px solid var(--er-border);
  position: sticky;
  top: 0;
  z-index: 100;
}

.header-inner {
  max-width: 1120px;
  margin: 0 auto;
  padding: 0 20px;
  height: 60px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}

.brand {
  display: flex;
  align-items: center;
  gap: 10px;
  font-weight: 700;
  font-size: 16px;
  color: var(--er-primary);
  white-space: nowrap;
}

.brand-badge {
  width: 30px;
  height: 30px;
  border-radius: 6px;
  background: var(--er-primary);
  color: #fff;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 13px;
  letter-spacing: 0.5px;
}

.header-right {
  display: flex;
  align-items: center;
  gap: 16px;
}

.nav-menu {
  border-bottom: none;
  background: transparent;
}

.user-area {
  display: flex;
  align-items: center;
  gap: 8px;
  padding-left: 12px;
  border-left: 1px solid var(--er-border);
  white-space: nowrap;
}

.user-name {
  font-size: 14px;
  font-weight: 500;
  color: var(--er-text);
}

.app-main {
  flex: 1;
  max-width: 1120px;
  width: 100%;
  margin: 0 auto;
  padding: 28px 20px 48px;
}
</style>
