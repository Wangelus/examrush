<script setup>
import { onMounted } from 'vue'
import { useAppStore } from '@/stores/app'

const appStore = useAppStore()

// 页面挂载完成后，自动发一次 GET /api/health 请求验证前后端联通
onMounted(() => {
  appStore.checkHealth()
})

const architectureLayers = [
  {
    name: '表现层（Frontend）',
    tech: 'Vue 3 + Vite + Element Plus',
    desc: '负责界面展示与用户交互，发 HTTP 请求拿 JSON，不直接碰数据库。',
  },
  {
    name: '业务层（Backend）',
    tech: 'FastAPI + Pydantic + Service',
    desc: '负责鉴权、判分、资料解析、AI 网关，把复杂逻辑集中保护在服务端。',
  },
  {
    name: '数据层（Database）',
    tech: 'SQLAlchemy ORM + SQLite',
    desc: '9 张结构化数据表持久化保存在单个 examrush.db 文件中，免安装即交付。',
  },
]
</script>

<template>
  <div class="home">
    <section class="hero-card">
      <div class="hero-tag">Vue 3 + FastAPI + SQLite · 前后端分离</div>
      <h1>ExamRush 期末冲刺刷题系统</h1>
      <p class="hero-desc">
        将散落在 Word、PDF、图片、Markdown 中的复习资料统一入库，提供在线练习、模拟考试、错题闭环、AI 出题与离线 HTML 刷题包导出。
      </p>
      <div class="hero-actions">
        <el-button type="primary" :loading="appStore.loadingHealth" @click="appStore.checkHealth">
          重新检测后端联通
        </el-button>
        <el-button tag="a" href="http://127.0.0.1:8000/docs" target="_blank">
          打开 FastAPI 接口文档 (Swagger)
        </el-button>
      </div>
    </section>

    <el-card class="status-card" shadow="never">
      <template #header>
        <div class="card-header">
          <span>实时联通状态（<code>GET /api/health</code>）</span>
          <el-tag v-if="appStore.health" type="success" effect="light">后端在线</el-tag>
          <el-tag v-else-if="appStore.loadingHealth" type="info">检测中...</el-tag>
          <el-tag v-else type="danger" effect="light">未连接后端</el-tag>
        </div>
      </template>

      <div v-if="appStore.health" class="metrics-grid">
        <div class="metric-item">
          <div class="metric-label">应用名称</div>
          <div class="metric-value text-sm">{{ appStore.health.app }}</div>
        </div>
        <div class="metric-item">
          <div class="metric-label">用户数 (user)</div>
          <div class="metric-value">{{ appStore.health.tables.user }}</div>
        </div>
        <div class="metric-item">
          <div class="metric-label">科目题库数 (subject)</div>
          <div class="metric-value">{{ appStore.health.tables.subject }}</div>
        </div>
        <div class="metric-item">
          <div class="metric-label">题目总数 (question)</div>
          <div class="metric-value">{{ appStore.health.tables.question }}</div>
        </div>
      </div>

      <el-alert
        v-else-if="appStore.healthError"
        :title="`连接失败：${appStore.healthError}`"
        type="warning"
        description="请确认已在 backend 目录启动 uvicorn：.venv\Scripts\uvicorn app.main:app --reload"
        show-icon
        :closable="false"
      />
    </el-card>

    <section class="arch-section">
      <h2>三层架构分工</h2>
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
  max-width: 760px;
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

.metric-value.text-sm {
  font-size: 15px;
  padding-top: 6px;
}

.arch-section h2 {
  font-size: 18px;
  margin: 0 0 14px;
  color: var(--er-text);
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
