<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'

const route = useRoute()
const activePath = computed(() => route.path)
</script>

<template>
  <div class="app-shell">
    <header class="app-header">
      <div class="header-inner">
        <router-link to="/" class="brand">
          <span class="brand-badge">ER</span>
          <span class="brand-text">ExamRush · 期末冲刺刷题系统</span>
        </router-link>

        <el-menu
          :default-active="activePath"
          mode="horizontal"
          :ellipsis="false"
          router
          class="nav-menu"
        >
          <el-menu-item index="/">系统概览</el-menu-item>
          <el-menu-item index="/practice">学生刷题</el-menu-item>
          <el-menu-item index="/admin">管理后台</el-menu-item>
        </el-menu>
      </div>
    </header>

    <main class="app-main">
      <!-- Vue Router 会把当前路径匹配的页面组件渲染到这里 -->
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
}

.brand {
  display: flex;
  align-items: center;
  gap: 10px;
  font-weight: 700;
  font-size: 16px;
  color: var(--er-primary);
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

.nav-menu {
  border-bottom: none;
  background: transparent;
}

.app-main {
  flex: 1;
  max-width: 1120px;
  width: 100%;
  margin: 0 auto;
  padding: 28px 20px 48px;
}
</style>
