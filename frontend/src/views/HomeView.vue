<script setup>
import { onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { useAppStore } from '@/stores/app'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const appStore = useAppStore()
const authStore = useAuthStore()

onMounted(() => {
  appStore.checkHealth()
})

const quickEntries = [
  {
    title: '刷题中心',
    desc: '顺序 / 随机 / 🔥 高频优先练习、倒计时模拟考试、艾宾浩斯错题本与离线 HTML 导出。',
    path: '/practice',
    btn: '进入刷题',
  },
  {
    title: '社区资料与众审',
    desc: '按学期·层次·专业·教师归档 Markdown 资料，SHA-256 防冗余、赞踩评论众审与 2~10 份多班聚合比对。',
    path: '/community',
    btn: '浏览社区',
  },
  {
    title: '学习统计看板',
    desc: '4 维 ECharts 可视化图表：近 7 天趋势、各题型正确率、模考成绩曲线与分考纲域高频必考榜。',
    path: '/stats',
    btn: '查看统计',
  },
  {
    title: '题库与 AI 管理后台',
    desc: 'Word / PDF / Skill HTML 导入、草稿审核发布、多厂商 AI 网关（DeepSeek 优先）与全站审计。',
    path: '/admin',
    btn: '进入后台',
    adminOnly: true,
  },
]

const architectureLayers = [
  {
    name: '表现层（Frontend）',
    tech: 'Vue 3 + Vite + Element Plus + ECharts',
    desc: '组件化单页应用，学术纸感排版，Axios 自动携带 JWT，打包后可由后端单端口直接托管。',
  },
  {
    name: '业务层（Backend）',
    tech: 'FastAPI + Pydantic + AI BFF 网关',
    desc: 'RBAC 权限拦截、规则拆题、无 eval Skill HTML 解析、自动判分、艾宾浩斯复习与多厂商 AI 适配。',
  },
  {
    name: '数据层（Database）',
    tech: 'SQLAlchemy 2 ORM + SQLite (13 张表)',
    desc: '零配置单文件数据库，涵盖用户、题库、模考、错题、社区众审、考纲频次与 AI 审计日志。',
  },
]
</script>

<template>
  <div class="home">
    <section class="hero-card">
      <div class="hero-tag">Vue 3 + FastAPI + SQLite · 期末速成刷题与社区众审平台</div>
      <h1>ExamRush 期末冲刺刷题系统</h1>
      <p class="hero-desc">
        把散落在 Word、PDF、图片、Markdown 与单文件讲义中的复习资料统一入库，提供分考纲域高频考点排序、在线练习、模拟考试、艾宾浩斯错题闭环、多厂商 AI 辅助出题及 100% 离线刷题包导出。
      </p>
      <div class="hero-actions">
        <el-button type="primary" @click="router.push(authStore.isLoggedIn ? '/practice' : '/login')">
          {{ authStore.isLoggedIn ? '立即开始刷题' : '登录 / 注册体验' }}
        </el-button>
        <el-button :loading="appStore.loadingHealth" @click="appStore.checkHealth">
          刷新系统状态
        </el-button>
        <el-button tag="a" href="/docs" target="_blank">
          FastAPI 接口文档 (Swagger)
        </el-button>
      </div>
    </section>

    <el-card class="status-card" shadow="never">
      <template #header>
        <div class="card-header">
          <span>系统实时状态（<code>GET /api/health</code>）</span>
          <el-tag v-if="appStore.health" type="success" effect="light">
            后端在线 · v{{ appStore.health.version || '1.0.0' }}
          </el-tag>
          <el-tag v-else-if="appStore.loadingHealth" type="info">检测中...</el-tag>
          <el-tag v-else type="danger" effect="light">未连接后端</el-tag>
        </div>
      </template>

      <div v-if="appStore.health" class="metrics-grid">
        <div class="metric-item">
          <div class="metric-label">注册用户 (user)</div>
          <div class="metric-value">{{ appStore.health.tables.user }}</div>
        </div>
        <div class="metric-item">
          <div class="metric-label">科目题库 (subject)</div>
          <div class="metric-value">{{ appStore.health.tables.subject }}</div>
        </div>
        <div class="metric-item">
          <div class="metric-label">题库总题量 (question)</div>
          <div class="metric-value">{{ appStore.health.tables.question }}</div>
        </div>
        <div class="metric-item">
          <div class="metric-label">社区共享资料 (study_material)</div>
          <div class="metric-value">{{ appStore.health.tables.study_material ?? 0 }}</div>
        </div>
      </div>

      <el-alert
        v-else-if="appStore.healthError"
        :title="`连接失败：${appStore.healthError}`"
        type="warning"
        description="请双击项目根目录的 start.bat，或在 backend 目录启动 uvicorn。"
        show-icon
        :closable="false"
      />
    </el-card>

    <section class="arch-section">
      <h2>核心功能模块</h2>
      <div class="entry-grid">
        <div v-for="entry in quickEntries" :key="entry.path" class="entry-card">
          <h3>{{ entry.title }}</h3>
          <p>{{ entry.desc }}</p>
          <el-button
            size="small"
            type="primary"
            plain
            :disabled="entry.adminOnly && authStore.isLoggedIn && !authStore.isAdmin"
            @click="router.push(entry.path)"
          >
            {{ entry.adminOnly && authStore.isLoggedIn && !authStore.isAdmin ? '仅管理员可进' : entry.btn }}
          </el-button>
        </div>
      </div>
    </section>

    <section class="arch-section">
      <h2>三层系统架构</h2>
      <div class="arch-grid">
        <div v-for="(layer, idx) in architectureLayers" :key="layer.name" class="arch-card">
          <div class="arch-step">0{{ idx + 1 }}</div>
          <h3>{{ layer.name }}</h3>
          <div class="arch-tech">{{ layer.tech }}</div>
          <p>{{ layer.desc }}</p>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.home {
  display: flex;
  flex-direction: column;
  gap: 24px;
}

.hero-card {
  background: var(--er-card);
  border: 1px solid var(--er-border);
  border-left: 4px solid var(--er-primary);
  border-radius: 10px;
  padding: 28px 32px;
}

.hero-tag {
  display: inline-block;
  font-size: 12px;
  font-weight: 600;
  color: var(--er-primary);
  background: var(--er-primary-soft);
  padding: 3px 10px;
  border-radius: 999px;
  margin-bottom: 12px;
}

.hero-card h1 {
  margin: 0 0 8px;
  font-size: 26px;
  color: var(--er-primary);
}

.hero-desc {
  margin: 0 0 20px;
  color: var(--er-muted);
  max-width: 780px;
}

.hero-actions {
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
}

.status-card {
  border-color: var(--er-border);
  border-radius: 10px;
}

.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-weight: 600;
}

.metrics-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 16px;
}

.metric-item {
  background: var(--er-bg);
  border: 1px solid var(--er-border);
  border-radius: 8px;
  padding: 16px;
}

.metric-label {
  font-size: 13px;
  color: var(--er-muted);
  margin-bottom: 6px;
}

.metric-value {
  font-size: 26px;
  font-weight: 700;
  color: var(--er-primary);
}

.arch-section h2 {
  font-size: 18px;
  margin: 0 0 14px;
  color: var(--er-text);
}

.entry-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(230px, 1fr));
  gap: 14px;
}

.entry-card {
  background: var(--er-card);
  border: 1px solid var(--er-border);
  border-radius: 10px;
  padding: 18px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.entry-card h3 {
  margin: 0;
  font-size: 15px;
  color: var(--er-primary);
}

.entry-card p {
  margin: 0;
  font-size: 13px;
  color: var(--er-muted);
  flex: 1;
}

.arch-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
  gap: 16px;
}

.arch-card {
  background: var(--er-card);
  border: 1px solid var(--er-border);
  border-radius: 10px;
  padding: 20px;
}

.arch-step {
  font-size: 12px;
  font-weight: 700;
  color: var(--er-primary);
  margin-bottom: 6px;
}

.arch-card h3 {
  margin: 0 0 4px;
  font-size: 16px;
}

.arch-tech {
  font-size: 12px;
  color: var(--er-warn);
  margin-bottom: 10px;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
}

.arch-card p {
  margin: 0;
  font-size: 14px;
  color: var(--er-muted);
}
</style>
