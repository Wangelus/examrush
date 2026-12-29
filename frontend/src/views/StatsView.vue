<script setup>
import { nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import * as echarts from 'echarts'
import http from '@/api/http'
import { downloadCustomPack, downloadOfflineHtml } from '@/utils/download'

const loading = ref(false)
const data = ref(null)

// 高频考点雷达状态
const subjects = ref([])
const hfLoading = ref(false)
const hfData = ref(null)
const hfFilters = reactive({
  subject_id: null,
  education_level: '',
  major: '',
  teacher_name: '',
})

const trendChartEl = ref(null)
const typeChartEl = ref(null)
const examChartEl = ref(null)
const hfChartEl = ref(null)

let trendChart = null
let typeChart = null
let examChart = null
let hfChart = null

function disposeCharts() {
  trendChart?.dispose()
  typeChart?.dispose()
  examChart?.dispose()
  hfChart?.dispose()
  trendChart = null
  typeChart = null
  examChart = null
  hfChart = null
}

function handleResize() {
  trendChart?.resize()
  typeChart?.resize()
  examChart?.resize()
  hfChart?.resize()
}

function renderOverviewCharts() {
  if (!data.value) return
  trendChart?.dispose()
  typeChart?.dispose()
  examChart?.dispose()

  if (trendChartEl.value) {
    trendChart = echarts.init(trendChartEl.value)
    const trend = data.value.daily_trend || []
    trendChart.setOption({
      tooltip: { trigger: 'axis' },
      legend: { data: ['刷题数', '正确率 (%)'], bottom: 0 },
      grid: { left: 42, right: 44, top: 24, bottom: 38 },
      xAxis: { type: 'category', data: trend.map((d) => d.date) },
      yAxis: [
        { type: 'value', name: '题数', minInterval: 1 },
        { type: 'value', name: '正确率%', min: 0, max: 100 },
      ],
      series: [
        {
          name: '刷题数',
          type: 'bar',
          barMaxWidth: 28,
          itemStyle: { color: '#2B4C7E', borderRadius: [4, 4, 0, 0] },
          data: trend.map((d) => d.answered),
        },
        {
          name: '正确率 (%)',
          type: 'line',
          yAxisIndex: 1,
          smooth: true,
          itemStyle: { color: '#2F7D57' },
          data: trend.map((d) => d.accuracy),
        },
      ],
    })
  }

  if (typeChartEl.value) {
    typeChart = echarts.init(typeChartEl.value)
    const types = data.value.type_accuracy || []
    typeChart.setOption({
      tooltip: {
        trigger: 'axis',
        formatter: (params) => {
          const t = types[params[0].dataIndex]
          return `${t.label}<br/>作答：${t.total} 次<br/>正确：${t.correct} 次<br/>正确率：${t.accuracy}%`
        },
      },
      grid: { left: 44, right: 20, top: 24, bottom: 30 },
      xAxis: { type: 'category', data: types.map((t) => t.label) },
      yAxis: { type: 'value', name: '正确率%', min: 0, max: 100 },
      series: [
        {
          type: 'bar',
          barMaxWidth: 34,
          data: types.map((t) => ({
            value: t.accuracy,
            itemStyle: {
              color: t.accuracy >= 80 ? '#2F7D57' : t.accuracy >= 60 ? '#2B4C7E' : '#C25E28',
              borderRadius: [4, 4, 0, 0],
            },
          })),
          label: { show: true, position: 'top', formatter: '{c}%' },
        },
      ],
    })
  }

  if (examChartEl.value) {
    examChart = echarts.init(examChartEl.value)
    const exams = data.value.exam_scores || []
    examChart.setOption({
      tooltip: {
        trigger: 'axis',
        formatter: (params) => {
          const item = exams[params[0].dataIndex]
          if (!item) return ''
          return `${item.subject_name} (${item.label})<br/>得分：${item.score} 分<br/>时间：${item.date}`
        },
      },
      grid: { left: 44, right: 24, top: 24, bottom: 30 },
      xAxis: { type: 'category', data: exams.map((e) => e.label) },
      yAxis: { type: 'value', name: '分数', min: 0, max: 100 },
      series: [
        {
          name: '模考成绩',
          type: 'line',
          smooth: true,
          symbolSize: 8,
          itemStyle: { color: '#2B4C7E' },
          areaStyle: { color: 'rgba(43, 76, 126, 0.12)' },
          data: exams.map((e) => e.score),
          markLine: {
            silent: true,
            symbol: 'none',
            lineStyle: { color: '#C25E28', type: 'dashed' },
            data: [{ yAxis: 60, name: '及格线' }],
          },
        },
      ],
    })
  }
}

function renderHfChart() {
  hfChart?.dispose()
  hfChart = null
  if (!hfData.value || !hfChartEl.value) return
  const dist = hfData.value.distribution || []
  const colorMap = {
    must: '#B83B3B',
    high: '#C25E28',
    normal: '#2B4C7E',
    ref: '#2A7B62',
    base: '#9CA3AF',
  }
  hfChart = echarts.init(hfChartEl.value)
  hfChart.setOption({
    tooltip: { trigger: 'axis' },
    grid: { left: 44, right: 20, top: 24, bottom: 32 },
    xAxis: { type: 'category', data: dist.map((d) => d.label) },
    yAxis: { type: 'value', name: '题数', minInterval: 1 },
    series: [
      {
        type: 'bar',
        barMaxWidth: 38,
        data: dist.map((d) => ({
          value: d.count,
          itemStyle: { color: colorMap[d.tier] || '#2B4C7E', borderRadius: [4, 4, 0, 0] },
        })),
        label: { show: true, position: 'top' },
      },
    ],
  })
}

async function loadHighFrequency() {
  hfLoading.value = true
  try {
    const params = {}
    if (hfFilters.subject_id) params.subject_id = hfFilters.subject_id
    if (hfFilters.education_level) params.education_level = hfFilters.education_level
    if (hfFilters.major) params.major = hfFilters.major
    if (hfFilters.teacher_name) params.teacher_name = hfFilters.teacher_name
    hfData.value = await http.get('/stats/high-frequency', { params })
    await nextTick()
    renderHfChart()
  } finally {
    hfLoading.value = false
  }
}

async function loadOverview() {
  loading.value = true
  try {
    const [ov, subjs] = await Promise.all([http.get('/stats/overview'), http.get('/subjects')])
    data.value = ov
    subjects.value = subjs
    await nextTick()
    renderOverviewCharts()
  } finally {
    loading.value = false
  }
}

function exportHighFreq(format) {
  const subj = subjects.value.find((s) => s.id === hfFilters.subject_id)
  downloadCustomPack({
    scope: 'high_freq',
    format,
    subject_id: hfFilters.subject_id,
    education_level: hfFilters.education_level,
    major: hfFilters.major,
    teacher_name: hfFilters.teacher_name,
    filenameHint: `${subj?.name || '全科'}-高频必考冲刺集`,
  })
}

onMounted(() => {
  loadOverview()
  loadHighFrequency()
  window.addEventListener('resize', handleResize)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', handleResize)
  disposeCharts()
})
</script>

<template>
  <div class="stats-page" v-loading="loading">
    <div class="page-head">
      <div>
        <h1>学习数据统计看板</h1>
        <p>ECharts 可视化呈现近 7 天刷题趋势、各题型薄弱项、模拟考试曲线与分考纲域高频考点分布。</p>
      </div>
      <el-button @click="() => { loadOverview(); loadHighFrequency() }" :loading="loading">刷新统计</el-button>
    </div>

    <template v-if="data">
      <div class="kpi-grid">
        <div class="kpi-card">
          <div class="kpi-label">累计刷题人次</div>
          <div class="kpi-val primary">{{ data.kpis.total_answered }}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">综合正确率</div>
          <div class="kpi-val ok">{{ data.kpis.overall_accuracy }}%</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">模拟考试 / 均分</div>
          <div class="kpi-val primary">{{ data.kpis.exam_count }} 场 · {{ data.kpis.avg_exam_score }} 分</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">未掌握 / 今日待复习</div>
          <div class="kpi-val warn">{{ data.kpis.active_wrong_count }} / {{ data.kpis.due_wrong_count }}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">收藏夹题数</div>
          <div class="kpi-val">{{ data.kpis.favorite_count }}</div>
        </div>
      </div>

      <el-card v-if="data.platform" shadow="never" class="platform-card">
        <template #header>
          <strong>全站运行总览（管理员视角）</strong>
        </template>
        <div class="platform-grid">
          <div>注册用户：<strong>{{ data.platform.total_users }}</strong>（学生 {{ data.platform.total_students }}）</div>
          <div>科目题库：<strong>{{ data.platform.total_subjects }}</strong></div>
          <div>已发布 / 草稿题：<strong>{{ data.platform.published_questions }} / {{ data.platform.draft_questions }}</strong></div>
          <div>AI 累计调用：<strong>{{ data.platform.ai_calls }}</strong> 次（{{ data.platform.ai_tokens }} Tokens）</div>
        </div>
      </el-card>

      <!-- 新增：分考纲域高频考点频率分布与必考榜 -->
      <el-card shadow="never" class="chart-card" v-loading="hfLoading">
        <template #header>
          <div class="hf-head">
            <strong>🔥 分考纲域高频考点频率分布与必考榜</strong>
            <div class="hf-filters">
              <el-select v-model="hfFilters.subject_id" filterable clearable size="small" placeholder="全部科目" style="width: 150px" @change="loadHighFrequency">
                <el-option v-for="s in subjects" :key="s.id" :label="s.name" :value="s.id" />
              </el-select>
              <el-select v-model="hfFilters.education_level" clearable size="small" placeholder="培养层次" style="width: 105px" @change="loadHighFrequency">
                <el-option v-for="lv in hfData?.facets?.education_levels || []" :key="lv" :label="lv" :value="lv" />
              </el-select>
              <el-select v-model="hfFilters.major" clearable size="small" placeholder="专业" style="width: 145px" @change="loadHighFrequency">
                <el-option v-for="mj in hfData?.facets?.majors || []" :key="mj" :label="mj" :value="mj" />
              </el-select>
              <el-select v-model="hfFilters.teacher_name" clearable size="small" placeholder="教师" style="width: 105px" @change="loadHighFrequency">
                <el-option v-for="t in hfData?.facets?.teachers || []" :key="t" :label="t" :value="t" />
              </el-select>
              <el-button type="primary" plain size="small" @click="exportHighFreq('html')">导出高频 HTML</el-button>
              <el-button plain size="small" @click="exportHighFreq('md')">导出高频 MD</el-button>
            </div>
          </div>
        </template>

        <el-row :gutter="16">
          <el-col :xs="24" :md="11">
            <div ref="hfChartEl" class="chart-box" />
          </el-col>
          <el-col :xs="24" :md="13">
            <el-table v-if="hfData?.top_questions?.length" :data="hfData.top_questions" size="small" max-height="270" stripe>
              <el-table-column label="重要度" width="84" align="center">
                <template #default="{ row }">
                  <el-tag :type="row.tier === 'must' ? 'danger' : row.tier === 'high' ? 'warning' : 'info'" size="small">
                    {{ row.score }} 分
                  </el-tag>
                </template>
              </el-table-column>
              <el-table-column label="标签 / 重合班次" width="165" show-overflow-tooltip>
                <template #default="{ row }">
                  <div>{{ row.label || '常规' }}</div>
                  <div v-if="row.same_scope_classes.length" class="sub-cls">
                    {{ row.same_scope_classes.join('、') }}
                  </div>
                </template>
              </el-table-column>
              <el-table-column prop="stem" label="题目摘要" show-overflow-tooltip />
            </el-table>
            <el-empty v-else description="在「社区资料」上传多班划重点并一键拆题入库后，此处将自动呈现高频必考榜" :image-size="64" />
          </el-col>
        </el-row>
      </el-card>

      <el-row :gutter="16">
        <el-col :xs="24" :md="12">
          <el-card shadow="never" class="chart-card">
            <template #header><strong>近 7 天刷题量与正确率趋势</strong></template>
            <div ref="trendChartEl" class="chart-box" />
          </el-card>
        </el-col>
        <el-col :xs="24" :md="12">
          <el-card shadow="never" class="chart-card">
            <template #header><strong>各题型正确率分布（识别薄弱题型）</strong></template>
            <div ref="typeChartEl" class="chart-box" />
          </el-card>
        </el-col>
      </el-row>

      <el-row :gutter="16">
        <el-col :xs="24" :md="12">
          <el-card shadow="never" class="chart-card">
            <template #header><strong>最近 10 次模拟考试成绩曲线</strong></template>
            <div v-if="data.exam_scores.length" ref="examChartEl" class="chart-box" />
            <el-empty v-else description="暂未完成模拟考试，交卷后自动生成成绩曲线" :image-size="72" />
          </el-card>
        </el-col>

        <el-col :xs="24" :md="12">
          <el-card shadow="never" class="chart-card">
            <template #header><strong>各科目掌握度与离线刷题包</strong></template>
            <el-table :data="data.subject_mastery" size="small" stripe>
              <el-table-column prop="subject_name" label="科目" min-width="120" show-overflow-tooltip />
              <el-table-column label="已刷/总题" width="90" align="center">
                <template #default="{ row }">{{ row.practiced_unique }} / {{ row.published_count }}</template>
              </el-table-column>
              <el-table-column label="正确率" width="76" align="center">
                <template #default="{ row }">{{ row.accuracy }}%</template>
              </el-table-column>
              <el-table-column prop="active_wrong_count" label="错题" width="60" align="center" />
              <el-table-column label="离线包" width="96" align="center">
                <template #default="{ row }">
                  <el-button
                    link
                    type="primary"
                    size="small"
                    :disabled="row.published_count === 0"
                    @click="downloadOfflineHtml(row.subject_id, row.subject_name)"
                  >
                    导出 HTML
                  </el-button>
                </template>
              </el-table-column>
            </el-table>
          </el-card>
        </el-col>
      </el-row>
    </template>
  </div>
</template>

<style scoped>
.stats-page {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.page-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.page-head h1 {
  margin: 0 0 4px;
  font-size: 22px;
  color: var(--er-primary);
}

.page-head p {
  margin: 0;
  font-size: 13px;
  color: var(--er-muted);
}

.kpi-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 12px;
}

.kpi-card {
  background: var(--er-card);
  border: 1px solid var(--er-border);
  border-radius: 10px;
  padding: 16px 18px;
}

.kpi-label {
  font-size: 12px;
  color: var(--er-muted);
  margin-bottom: 6px;
}

.kpi-val {
  font-size: 22px;
  font-weight: 700;
  color: var(--er-text);
}

.kpi-val.primary {
  color: var(--er-primary);
}

.kpi-val.ok {
  color: var(--er-success);
}

.kpi-val.warn {
  color: var(--er-warn);
}

.platform-card,
.chart-card {
  border-color: var(--er-border);
  border-radius: 10px;
  margin-bottom: 4px;
}

.platform-grid {
  display: flex;
  flex-wrap: wrap;
  gap: 20px;
  font-size: 14px;
}

.hf-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
}

.hf-filters {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.sub-cls {
  font-size: 11px;
  color: var(--er-muted);
}

.chart-box {
  width: 100%;
  height: 270px;
}
</style>
