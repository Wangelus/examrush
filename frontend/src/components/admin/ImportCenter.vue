<script setup>
import { onMounted, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { UploadFilled } from '@element-plus/icons-vue'
import http from '@/api/http'

const props = defineProps({
  subjects: { type: Array, required: true },
  defaultSubjectId: { type: Number, default: null },
})

const emit = defineEmits(['imported', 'review-job'])

const TYPE_LABELS = {
  single: '单选',
  multi: '多选',
  judge: '判断',
  blank: '填空',
  subjective: '简答/计算',
}

const mode = ref('file')
const importing = ref(false)
const selectedFile = ref(null)
const lastResult = ref(null)
const jobs = ref([])
const loadingJobs = ref(false)

const form = reactive({
  subject_id: null,
  source_group: '',
  auto_publish: false,
  textContent: '',
})

watch(
  () => [props.defaultSubjectId, props.subjects],
  () => {
    if (props.defaultSubjectId) {
      form.subject_id = props.defaultSubjectId
    } else if (!form.subject_id && props.subjects.length) {
      form.subject_id = props.subjects[0].id
    }
  },
  { immediate: true },
)

async function loadJobs() {
  loadingJobs.value = true
  try {
    jobs.value = await http.get('/imports')
  } finally {
    loadingJobs.value = false
  }
}

onMounted(loadJobs)

function handleFileChange(uploadFile) {
  selectedFile.value = uploadFile.raw
  if (!form.source_group && uploadFile.name) {
    form.source_group = uploadFile.name.replace(/\.[^.]+$/, '')
  }
}

function handleFileRemove() {
  selectedFile.value = null
}

function fillSampleText() {
  mode.value = 'text'
  form.source_group = '操作系统示例题'
  form.textContent = `一、单选题
1．一个进程的读磁盘操作完成后，操作系统针对该进程必做的是_________。
A．降低进程优先级
B．修改进程状态为就绪态
C．增加进程时间片大小
D．给进程分配用户内存空间
【答案】B
【解析】I/O 完成后设备发出中断，操作系统唤醒该进程，将其由阻塞态改为就绪态。

二、判断题
2．并发性是指若干事件在同一时间间隔内发生。
【答案】对
【解析】同一时刻发生称为并行，同一时间间隔内交替执行称为并发。`
}

async function submitFileImport() {
  if (!form.subject_id) {
    ElMessage.warning('请先选择目标科目（如无科目请先到「题库管理」新建）')
    return
  }
  if (!selectedFile.value) {
    ElMessage.warning('请先选择一个 .docx / .md / .txt / .pdf 文件')
    return
  }
  importing.value = true
  try {
    const fd = new FormData()
    fd.append('subject_id', String(form.subject_id))
    fd.append('source_group', form.source_group.trim())
    fd.append('auto_publish', String(form.auto_publish))
    fd.append('file', selectedFile.value)

    const res = await http.post('/imports/upload', fd, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 60000,
    })
    lastResult.value = res
    if (res.imported_count > 0) {
      ElMessage.success(`解析完成：共导入 ${res.imported_count} 道题目`)
    } else {
      ElMessage.warning(res.job.message)
    }
    loadJobs()
    emit('imported')
  } finally {
    importing.value = false
  }
}

async function submitTextImport() {
  if (!form.subject_id) {
    ElMessage.warning('请先选择目标科目')
    return
  }
  if (!form.textContent.trim()) {
    ElMessage.warning('请先粘贴题库文本')
    return
  }
  importing.value = true
  try {
    const res = await http.post('/imports/text', {
      subject_id: form.subject_id,
      source_group: form.source_group.trim() || '手动粘贴',
      content: form.textContent,
      auto_publish: form.auto_publish,
    })
    lastResult.value = res
    if (res.imported_count > 0) {
      ElMessage.success(`解析完成：共导入 ${res.imported_count} 道题目`)
    } else {
      ElMessage.warning(res.job.message)
    }
    loadJobs()
    emit('imported')
  } finally {
    importing.value = false
  }
}
</script>

<template>
  <div class="import-center">
    <div class="config-row">
      <el-form inline>
        <el-form-item label="目标科目" required>
          <el-select v-model="form.subject_id" filterable placeholder="选择科目" style="width: 210px">
            <el-option v-for="s in props.subjects" :key="s.id" :label="s.name" :value="s.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="题源分组名">
          <el-input v-model="form.source_group" placeholder="留空默认取文件名" style="width: 220px" />
        </el-form-item>
        <el-form-item label="入库状态">
          <el-switch
            v-model="form.auto_publish"
            active-text="直接发布"
            inactive-text="先存草稿审核"
          />
        </el-form-item>
      </el-form>
    </div>

    <el-tabs v-model="mode" type="border-card" class="mode-tabs">
      <el-tab-pane label="上传文件（.docx / .md / .txt / .pdf / Skill .html）" name="file">
        <el-upload
          drag
          :auto-upload="false"
          :limit="1"
          accept=".docx,.md,.txt,.pdf,.html"
          :on-change="handleFileChange"
          :on-remove="handleFileRemove"
        >
          <el-icon class="el-icon--upload"><UploadFilled /></el-icon>
          <div class="el-upload__text">将复习资料拖到此处，或 <em>点击选择文件</em></div>
          <template #tip>
            <div class="el-upload__tip">
              支持 Word（.docx，自动保留题目中的表格）、Markdown、纯文本、文字版 PDF，以及你用 Skill 生成的单文件刷题网页（.html，安全抽取 QUESTIONS，零代码执行）。图片与扫描 PDF 请在「AI 出题与网关设置」中使用视觉识题。
            </div>
          </template>
        </el-upload>

        <div class="action-bar">
          <el-button type="primary" :loading="importing" @click="submitFileImport">
            开始规则解析并导入
          </el-button>
        </div>
      </el-tab-pane>

      <el-tab-pane label="粘贴文本 / Markdown" name="text">
        <el-input
          v-model="form.textContent"
          type="textarea"
          :rows="9"
          placeholder="直接粘贴题目文本，支持 1. / 1． 题号、A. B. C. D. 选项、【答案】、【解析】等常见格式"
        />
        <div class="action-bar">
          <el-button type="primary" :loading="importing" @click="submitTextImport">
            解析文本并导入
          </el-button>
          <el-button @click="fillSampleText">填入示例文本</el-button>
        </div>
      </el-tab-pane>
    </el-tabs>

    <el-card v-if="lastResult" shadow="never" class="result-card">
      <template #header>
        <div class="result-header">
          <span>
            本次导入结果：
            <strong class="count">{{ lastResult.imported_count }}</strong> 题
            <span v-for="(cnt, t) in lastResult.type_summary" :key="t" class="type-pill">
              {{ TYPE_LABELS[t] || t }} {{ cnt }}
            </span>
          </span>
          <el-button
            v-if="lastResult.imported_count > 0"
            type="primary"
            size="small"
            @click="emit('review-job', { subjectId: lastResult.job.subject_id, importJobId: lastResult.job.id })"
          >
            去审核并发布这些题目
          </el-button>
        </div>
      </template>

      <p class="result-msg">{{ lastResult.job.message }}</p>

      <el-table v-if="lastResult.preview.length" :data="lastResult.preview" size="small" stripe>
        <el-table-column prop="source_badge" label="题源" width="170" show-overflow-tooltip />
        <el-table-column label="题型" width="90">
          <template #default="{ row }">{{ TYPE_LABELS[row.type] || row.type }}</template>
        </el-table-column>
        <el-table-column prop="stem" label="题干预览（前 10 题）" show-overflow-tooltip />
      </el-table>
    </el-card>

    <div class="history-section">
      <h3>最近导入记录</h3>
      <el-table :data="jobs" v-loading="loadingJobs" size="small" stripe>
        <el-table-column prop="id" label="任务#" width="72" />
        <el-table-column prop="subject_name" label="科目" width="150" show-overflow-tooltip />
        <el-table-column prop="filename" label="文件名" min-width="180" show-overflow-tooltip />
        <el-table-column prop="file_type" label="格式" width="76" />
        <el-table-column prop="question_count" label="题数" width="70" align="center" />
        <el-table-column label="状态" width="84">
          <template #default="{ row }">
            <el-tag :type="row.status === 'done' ? 'success' : 'danger'" size="small">
              {{ row.status === 'done' ? '成功' : '未识别' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="message" label="说明" min-width="200" show-overflow-tooltip />
        <el-table-column label="操作" width="96">
          <template #default="{ row }">
            <el-button
              v-if="row.question_count > 0"
              link
              type="primary"
              size="small"
              @click="emit('review-job', { subjectId: row.subject_id, importJobId: row.id })"
            >
              查看题目
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>
  </div>
</template>

<style scoped>
.import-center {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.mode-tabs {
  border-radius: 8px;
  box-shadow: none;
}

.action-bar {
  margin-top: 14px;
  display: flex;
  gap: 10px;
}

.result-card {
  border-color: var(--er-border);
  border-radius: 8px;
  background: var(--er-bg);
}

.result-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.count {
  color: var(--er-primary);
  font-size: 16px;
}

.type-pill {
  display: inline-block;
  margin-left: 8px;
  font-size: 12px;
  padding: 1px 8px;
  border-radius: 999px;
  background: var(--er-primary-soft);
  color: var(--er-primary);
}

.result-msg {
  margin: 0 0 10px;
  font-size: 13px;
  color: var(--er-muted);
}

.history-section h3 {
  margin: 0 0 10px;
  font-size: 15px;
  color: var(--er-text);
}
</style>
