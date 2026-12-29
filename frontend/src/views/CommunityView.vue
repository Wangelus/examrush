<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { UploadFilled } from '@element-plus/icons-vue'
import http from '@/api/http'
import { useAuthStore } from '@/stores/auth'
import { renderMarkdown } from '@/utils/markdown'
import { downloadCommunityMd } from '@/utils/download'

const authStore = useAuthStore()

const STAGES = ['期末划重点', '单元测试', '期中考试', '平时作业', '历年真题']
const LEVELS = ['本科', '专科', '专升本', '通用']
const REVIEW_META = {
  verified: { label: '✨ 社区精选', type: 'success' },
  reviewing: { label: '众审中', type: 'info' },
  folded: { label: '已折叠（争议较多）', type: 'warning' },
}
const COMMENT_TAGS = {
  general: { label: '普通讨论', type: 'info' },
  verified: { label: '✅ 已核对无误', type: 'success' },
  correction: { label: '⚠️ 纠错建议', type: 'danger' },
}

const subjects = ref([])
const materials = ref([])
const facets = ref({ semesters: [], majors: [], teachers: [] })
const loading = ref(false)

const filters = reactive({
  subject_id: null,
  education_level: '',
  major: '',
  teacher_name: '',
  stage: '',
  review_status: '',
  keyword: '',
})

// 上传弹窗
const uploadVisible = ref(false)
const uploadMode = ref('file')
const uploading = ref(false)
const uploadFile = ref(null)
const uploadForm = reactive({
  subject_id: null,
  title: '',
  semester: '2026-2027-1',
  education_level: '本科',
  major: '计算机科学与技术',
  teacher_name: '',
  class_name: '',
  stage: '期末划重点',
  content_md: '',
})

// 在线阅读与众审抽屉
const detailVisible = ref(false)
const loadingDetail = ref(false)
const detail = ref(null) // { material, comments }
const extracting = ref(false)

// 评论输入
const commentForm = reactive({
  content: '',
  tag: 'general',
  parent_id: null,
  reply_to_name: '',
})
const postingComment = ref(false)

// 多班聚合比对弹窗（支持 2~10 份资料）
const compareVisible = ref(false)
const comparing = ref(false)
const compareIds = ref([])
const compareResult = ref(null)
const showUniqueInCompare = ref(false)

const detailHtml = computed(() => renderMarkdown(detail.value?.material?.content_md || ''))

async function loadSubjects() {
  subjects.value = await http.get('/subjects')
  if (subjects.value.length && !uploadForm.subject_id) {
    uploadForm.subject_id = subjects.value[0].id
  }
}

async function loadMaterials() {
  loading.value = true
  try {
    const params = {}
    if (filters.subject_id) params.subject_id = filters.subject_id
    if (filters.education_level) params.education_level = filters.education_level
    if (filters.major) params.major = filters.major
    if (filters.teacher_name) params.teacher_name = filters.teacher_name
    if (filters.stage) params.stage = filters.stage
    if (filters.review_status) params.review_status = filters.review_status
    if (filters.keyword.trim()) params.keyword = filters.keyword.trim()

    const data = await http.get('/community/materials', { params })
    materials.value = data.items
    facets.value = data.facets
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  loadSubjects()
  loadMaterials()
})

async function openDetail(matId) {
  detailVisible.value = true
  loadingDetail.value = true
  commentForm.parent_id = null
  commentForm.reply_to_name = ''
  try {
    detail.value = await http.get(`/community/materials/${matId}`)
  } finally {
    loadingDetail.value = false
  }
}

async function handleVote(mat, targetVal) {
  const nextVal = mat.my_vote === targetVal ? 0 : targetVal
  const res = await http.post(`/community/materials/${mat.id}/vote`, { value: nextVal })
  mat.my_vote = res.my_vote
  mat.upvotes = res.upvotes
  mat.downvotes = res.downvotes
  mat.net_score = res.net_score
  mat.review_status = res.review_status
  // 同步列表与详情抽屉
  const inList = materials.value.find((x) => x.id === mat.id)
  if (inList) Object.assign(inList, res)
  if (detail.value?.material?.id === mat.id) Object.assign(detail.value.material, res)
}

function handleFileChange(f) {
  uploadFile.value = f.raw
  if (!uploadForm.title && f.name) {
    uploadForm.title = f.name.replace(/\.[^.]+$/, '')
  }
}

async function submitUpload() {
  const chosenSubject = uploadForm.subject_id
  if (chosenSubject === null || chosenSubject === undefined || String(chosenSubject).trim() === '') {
    ElMessage.warning('请选择已有科目，或输入新科目名称后回车')
    return
  }
  // 支持模糊搜索选中已有科目（数字 ID）或输入新科目名称直接创建（字符串）
  const isExistingId =
    typeof chosenSubject === 'number' && subjects.value.some((s) => s.id === chosenSubject)

  uploading.value = true
  try {
    let res
    if (uploadMode.value === 'file') {
      if (!uploadFile.value) {
        ElMessage.warning('请先选择 .docx / .md / .txt / .pdf 文件')
        return
      }
      const fd = new FormData()
      if (isExistingId) {
        fd.append('subject_id', String(chosenSubject))
      } else {
        fd.append('subject_name', String(chosenSubject).trim())
      }
      fd.append('title', uploadForm.title.trim())
      fd.append('semester', uploadForm.semester.trim())
      fd.append('education_level', uploadForm.education_level)
      fd.append('major', uploadForm.major.trim() || '通用')
      fd.append('teacher_name', uploadForm.teacher_name.trim())
      fd.append('class_name', uploadForm.class_name.trim())
      fd.append('stage', uploadForm.stage)
      fd.append('file', uploadFile.value)
      res = await http.post('/community/materials/upload', fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
        timeout: 60000,
      })
    } else {
      if (!uploadForm.title.trim() || uploadForm.content_md.trim().length < 10) {
        ElMessage.warning('请填写标题和至少 10 个字的资料正文')
        return
      }
      const payload = {
        title: uploadForm.title.trim(),
        semester: uploadForm.semester.trim(),
        education_level: uploadForm.education_level,
        major: uploadForm.major.trim() || '通用',
        teacher_name: uploadForm.teacher_name.trim(),
        class_name: uploadForm.class_name.trim(),
        stage: uploadForm.stage,
        content_md: uploadForm.content_md,
      }
      if (isExistingId) {
        payload.subject_id = chosenSubject
      } else {
        payload.subject_name = String(chosenSubject).trim()
      }
      res = await http.post('/community/materials/text', payload)
    }

    if (res.deduplicated) {
      ElMessage.warning(res.message)
    } else {
      ElMessage.success(res.message)
    }
    uploadVisible.value = false
    uploadForm.title = ''
    uploadForm.content_md = ''
    uploadFile.value = null
    // 刷新科目列表（如果刚刚自动创建了新科目，立即出现在所有下拉框中）
    await loadSubjects()
    uploadForm.subject_id = res.material.subject_id
    loadMaterials()
    openDetail(res.material.id)
  } finally {
    uploading.value = false
  }
}

function setReplyTo(comment) {
  commentForm.parent_id = comment.id
  commentForm.reply_to_name = comment.author_name
}

async function submitComment() {
  if (!detail.value || !commentForm.content.trim()) {
    ElMessage.warning('请输入评论内容')
    return
  }
  postingComment.value = true
  try {
    await http.post(`/community/materials/${detail.value.material.id}/comments`, {
      content: commentForm.content.trim(),
      parent_id: commentForm.parent_id,
      tag: commentForm.tag,
    })
    commentForm.content = ''
    commentForm.parent_id = null
    commentForm.reply_to_name = ''
    ElMessage.success('评论已发布')
    openDetail(detail.value.material.id)
    loadMaterials()
  } finally {
    postingComment.value = false
  }
}

async function handleDeleteComment(commentId) {
  await http.delete(`/community/comments/${commentId}`)
  ElMessage.success('评论已删除')
  if (detail.value) openDetail(detail.value.material.id)
  loadMaterials()
}

async function handleDeleteMaterial(mat) {
  try {
    await ElMessageBox.confirm(`确定删除资料「${mat.title}」吗？`, '确认删除', { type: 'warning' })
  } catch {
    return
  }
  await http.delete(`/community/materials/${mat.id}`)
  ElMessage.success('已删除')
  detailVisible.value = false
  loadMaterials()
}

async function handleExtractToBank(mat) {
  extracting.value = true
  try {
    const res = await http.post(`/community/materials/${mat.id}/extract-to-bank`, { auto_publish: false })
    ElMessage.success(res.message)
    openDetail(mat.id)
  } finally {
    extracting.value = false
  }
}

function openCompare() {
  compareResult.value = null
  showUniqueInCompare.value = false
  compareIds.value = materials.value.slice(0, Math.min(4, materials.value.length)).map((m) => m.id)
  compareVisible.value = true
}

function selectAllForCompare() {
  compareIds.value = materials.value.slice(0, 10).map((m) => m.id)
}

async function runCompare() {
  if (compareIds.value.length < 2) {
    ElMessage.warning('请至少选择 2 份资料进行比对（最多 10 份）')
    return
  }
  comparing.value = true
  try {
    compareResult.value = await http.post('/community/materials/compare', {
      material_ids: compareIds.value,
    })
  } finally {
    comparing.value = false
  }
}
</script>

<template>
  <div class="community-page">
    <div class="page-head">
      <div>
        <h1>社区资料与众审中心</h1>
        <p>按「学期 · 培养层次 · 专业 · 教师 · 班级」归档，统一转 Markdown 在线阅读、SHA-256 防冗余、赞踩评论众审及双班划题比对。</p>
      </div>
      <div class="head-actions">
        <el-button @click="openCompare">多班资料重合比对</el-button>
        <el-button type="primary" @click="uploadVisible = true">分享上传资料</el-button>
      </div>
    </div>

    <el-card shadow="never" class="main-card">
      <div class="filter-bar">
        <el-select v-model="filters.subject_id" filterable clearable placeholder="搜索/选择科目" style="width: 175px" @change="loadMaterials">
          <el-option v-for="s in subjects" :key="s.id" :label="s.name" :value="s.id" />
        </el-select>
        <el-select v-model="filters.education_level" clearable placeholder="培养层次" style="width: 110px" @change="loadMaterials">
          <el-option v-for="l in LEVELS" :key="l" :label="l" :value="l" />
        </el-select>
        <el-select v-model="filters.major" clearable placeholder="专业" style="width: 155px" @change="loadMaterials">
          <el-option v-for="mj in facets.majors" :key="mj" :label="mj" :value="mj" />
        </el-select>
        <el-select v-model="filters.teacher_name" clearable placeholder="任课教师" style="width: 120px" @change="loadMaterials">
          <el-option v-for="t in facets.teachers" :key="t" :label="t" :value="t" />
        </el-select>
        <el-select v-model="filters.stage" clearable placeholder="阶段" style="width: 120px" @change="loadMaterials">
          <el-option v-for="st in STAGES" :key="st" :label="st" :value="st" />
        </el-select>
        <el-select v-model="filters.review_status" clearable placeholder="众审状态" style="width: 125px" @change="loadMaterials">
          <el-option label="✨ 社区精选" value="verified" />
          <el-option label="众审中" value="reviewing" />
          <el-option label="已折叠" value="folded" />
        </el-select>
        <el-input
          v-model="filters.keyword"
          placeholder="搜索标题或内容"
          clearable
          style="width: 180px"
          @keyup.enter="loadMaterials"
          @clear="loadMaterials"
        />
        <el-button @click="loadMaterials">筛选</el-button>
      </div>

      <div v-loading="loading" class="mat-list">
        <template v-if="materials.length">
          <article
            v-for="m in materials"
            :key="m.id"
            class="mat-card"
            :class="{ 'is-folded': m.review_status === 'folded' }"
          >
            <div class="mat-top">
              <div class="mat-title-row">
                <h3 @click="openDetail(m.id)">{{ m.title }}</h3>
                <el-tag :type="REVIEW_META[m.review_status]?.type || 'info'" size="small">
                  {{ REVIEW_META[m.review_status]?.label || m.review_status }}
                </el-tag>
                <el-tag v-if="m.confirmation_count > 1" type="warning" size="small" effect="plain">
                  已获 {{ m.confirmation_count }} 份同源印证
                </el-tag>
              </div>
              <div class="mat-actions">
                <el-button
                  size="small"
                  :type="m.my_vote === 1 ? 'success' : 'default'"
                  plain
                  @click="handleVote(m, 1)"
                >
                  👍 {{ m.upvotes }}
                </el-button>
                <el-button
                  size="small"
                  :type="m.my_vote === -1 ? 'danger' : 'default'"
                  plain
                  @click="handleVote(m, -1)"
                >
                  👎 {{ m.downvotes }}
                </el-button>
                <el-button type="primary" size="small" @click="openDetail(m.id)">阅读与众审 ({{ m.comment_count }})</el-button>
              </div>
            </div>

            <div class="scope-row">
              <span class="scope-pill">{{ m.subject_name }}</span>
              <span class="scope-pill scope-key">{{ m.semester }} · {{ m.education_level }} · {{ m.major }}</span>
              <span v-if="m.teacher_name" class="meta-chip">教师：{{ m.teacher_name }}</span>
              <span v-if="m.class_name" class="meta-chip">班级：{{ m.class_name }}</span>
              <span class="meta-chip">阶段：{{ m.stage }}</span>
              <span class="meta-chip">上传者：{{ m.uploader_name }}</span>
            </div>

            <p class="mat-preview">{{ m.preview }}...</p>
          </article>
        </template>

        <el-empty v-else description="社区暂时还没有分享资料，点击右上角「分享上传资料」成为第一位贡献者！" />
      </div>
    </el-card>

    <!-- 弹窗 1：分享上传资料 -->
    <el-dialog v-model="uploadVisible" title="分享复习资料（自动统一转为 Markdown + SHA-256 去重）" width="600px">
      <el-form label-position="top">
        <el-row :gutter="12">
          <el-col :span="12">
            <el-form-item label="所属科目（支持搜索，无则直接输入新建）" required>
              <el-select
                v-model="uploadForm.subject_id"
                filterable
                allow-create
                default-first-option
                clearable
                placeholder="输入关键词搜索，或直接填新科目名回车"
                style="width: 100%"
              >
                <el-option v-for="s in subjects" :key="s.id" :label="s.name" :value="s.id" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="阶段">
              <el-select v-model="uploadForm.stage" style="width: 100%">
                <el-option v-for="st in STAGES" :key="st" :label="st" :value="st" />
              </el-select>
            </el-form-item>
          </el-col>
        </el-row>

        <el-row :gutter="12">
          <el-col :span="8">
            <el-form-item label="学期">
              <el-input v-model="uploadForm.semester" placeholder="如 2026-2027-1" />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="培养层次（隔离同卷域）">
              <el-select v-model="uploadForm.education_level" style="width: 100%">
                <el-option v-for="l in LEVELS" :key="l" :label="l" :value="l" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="专业（隔离同卷域）">
              <el-input v-model="uploadForm.major" placeholder="如 计算机科学与技术" />
            </el-form-item>
          </el-col>
        </el-row>

        <el-row :gutter="12">
          <el-col :span="12">
            <el-form-item label="任课教师">
              <el-input v-model="uploadForm.teacher_name" placeholder="如 张忱" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="班级">
              <el-input v-model="uploadForm.class_name" placeholder="如 计科1班" />
            </el-form-item>
          </el-col>
        </el-row>

        <el-form-item label="资料标题">
          <el-input v-model="uploadForm.title" placeholder="如：操作系统期末划重点整理（计科1班）" />
        </el-form-item>

        <el-tabs v-model="uploadMode" type="border-card" style="box-shadow: none">
          <el-tab-pane label="上传文件 (.docx / .md / .txt / .pdf)" name="file">
            <el-upload
              drag
              :auto-upload="false"
              :limit="1"
              accept=".docx,.md,.txt,.pdf"
              :on-change="handleFileChange"
              :on-remove="() => (uploadFile = null)"
            >
              <el-icon class="el-icon--upload"><UploadFilled /></el-icon>
              <div class="el-upload__text">拖入复习文档或 <em>点击选择</em>（自动转为 Markdown，相同文件自动合并去重）</div>
            </el-upload>
          </el-tab-pane>
          <el-tab-pane label="直接粘贴 Markdown / 文本" name="text">
            <el-input v-model="uploadForm.content_md" type="textarea" :rows="7" placeholder="粘贴老师划的重点或题目..." />
          </el-tab-pane>
        </el-tabs>
      </el-form>

      <template #footer>
        <el-button @click="uploadVisible = false">取消</el-button>
        <el-button type="primary" :loading="uploading" @click="submitUpload">转 Markdown 并分享</el-button>
      </template>
    </el-dialog>

    <!-- 抽屉：在线阅读 Markdown + 点赞踩 + 评论楼中楼 -->
    <el-drawer v-model="detailVisible" title="社区资料在线阅读与众审" size="680px">
      <div v-loading="loadingDetail" v-if="detail">
        <div class="drawer-head">
          <h2>{{ detail.material.title }}</h2>
          <div class="scope-row">
            <el-tag :type="REVIEW_META[detail.material.review_status]?.type || 'info'" size="small">
              {{ REVIEW_META[detail.material.review_status]?.label }}（净赞 {{ detail.material.net_score }}，≥3 精选）
            </el-tag>
            <span class="scope-pill scope-key">
              {{ detail.material.semester }} · {{ detail.material.education_level }} · {{ detail.material.major }}
            </span>
            <span v-if="detail.material.teacher_name" class="meta-chip">教师：{{ detail.material.teacher_name }}</span>
            <span v-if="detail.material.class_name" class="meta-chip">班级：{{ detail.material.class_name }}</span>
            <span class="meta-chip">指纹：<code>{{ detail.material.content_hash }}</code></span>
          </div>

          <div v-if="detail.material.confirmations?.length" class="conf-box">
            <strong>SHA-256 防冗余印证记录（{{ detail.material.confirmations.length }} 条合并）：</strong>
            <span v-for="(c, i) in detail.material.confirmations" :key="i" class="conf-pill">
              {{ c.class_name || c.major }}（{{ c.user_name }} · {{ c.at }}）
            </span>
          </div>

          <div class="drawer-actions">
            <el-button
              size="small"
              :type="detail.material.my_vote === 1 ? 'success' : 'default'"
              @click="handleVote(detail.material, 1)"
            >
              👍 认可 ({{ detail.material.upvotes }})
            </el-button>
            <el-button
              size="small"
              :type="detail.material.my_vote === -1 ? 'danger' : 'default'"
              @click="handleVote(detail.material, -1)"
            >
              👎 有误/存疑 ({{ detail.material.downvotes }})
            </el-button>
            <el-button size="small" @click="downloadCommunityMd(detail.material.id, detail.material.title)">
              下载 .md
            </el-button>
            <el-button
              v-if="authStore.isAdmin"
              type="primary"
              size="small"
              :loading="extracting"
              @click="handleExtractToBank(detail.material)"
            >
              一键去重拆题入库
            </el-button>
            <el-button
              v-if="authStore.isAdmin || detail.material.uploader_id === authStore.user?.id"
              type="danger"
              size="small"
              link
              @click="handleDeleteMaterial(detail.material)"
            >
              删除资料
            </el-button>
          </div>
        </div>

        <div class="md-reader" v-html="detailHtml" />

        <el-divider>社区众审评论与回复（{{ detail.material.comment_count }}）</el-divider>

        <div class="comment-editor">
          <div class="editor-top">
            <el-radio-group v-model="commentForm.tag" size="small">
              <el-radio-button value="general">普通讨论</el-radio-button>
              <el-radio-button value="verified">✅ 已核对无误</el-radio-button>
              <el-radio-button value="correction">⚠️ 指出错题</el-radio-button>
            </el-radio-group>
            <span v-if="commentForm.parent_id" class="reply-hint">
              回复 @{{ commentForm.reply_to_name }}
              <el-button link size="small" @click="commentForm.parent_id = null">取消</el-button>
            </span>
          </div>
          <el-input
            v-model="commentForm.content"
            type="textarea"
            :rows="2"
            placeholder="写下你的审核意见、错题更正或重点补充..."
          />
          <div style="text-align: right; margin-top: 8px">
            <el-button type="primary" size="small" :loading="postingComment" @click="submitComment">发表评议</el-button>
          </div>
        </div>

        <div class="comment-list">
          <div v-for="c in detail.comments" :key="c.id" class="comment-item">
            <div class="c-head">
              <div class="c-author">
                <strong>{{ c.author_name }}</strong>
                <el-tag v-if="c.author_role === 'admin'" type="warning" size="small">管理员</el-tag>
                <el-tag :type="COMMENT_TAGS[c.tag]?.type || 'info'" size="small" effect="plain">
                  {{ COMMENT_TAGS[c.tag]?.label || c.tag }}
                </el-tag>
              </div>
              <div>
                <el-button link type="primary" size="small" @click="setReplyTo(c)">回复</el-button>
                <el-button
                  v-if="authStore.isAdmin || c.user_id === authStore.user?.id"
                  link
                  type="danger"
                  size="small"
                  @click="handleDeleteComment(c.id)"
                >
                  删除
                </el-button>
              </div>
            </div>
            <div class="c-body">{{ c.content }}</div>

            <!-- 楼中楼子回复 -->
            <div v-if="c.replies?.length" class="reply-list">
              <div v-for="r in c.replies" :key="r.id" class="reply-item">
                <div class="c-head">
                  <div class="c-author">
                    <strong>{{ r.author_name }}</strong>
                    <el-tag :type="COMMENT_TAGS[r.tag]?.type || 'info'" size="small" effect="plain">
                      {{ COMMENT_TAGS[r.tag]?.label }}
                    </el-tag>
                  </div>
                  <el-button
                    v-if="authStore.isAdmin || r.user_id === authStore.user?.id"
                    link
                    type="danger"
                    size="small"
                    @click="handleDeleteComment(r.id)"
                  >
                    删除
                  </el-button>
                </div>
                <div class="c-body">{{ r.content }}</div>
              </div>
            </div>
          </div>
          <el-empty v-if="!detail.comments?.length" description="暂无评议，欢迎抢先核对并点评" :image-size="60" />
        </div>
      </div>
    </el-drawer>

    <!-- 弹窗 2：多班 / 跨层次资料聚合同频比对（支持 2~10 份） -->
    <el-dialog v-model="compareVisible" title="多班 / 跨层次资料重合比对（支持 2~10 份）" width="880px">
      <div class="compare-picker">
        <el-select
          v-model="compareIds"
          multiple
          collapse-tags
          collapse-tags-tooltip
          :multiple-limit="10"
          placeholder="选择 2~10 份资料（如 计科1班、计科2班、计科3班 或 专科班）"
          style="flex: 1"
        >
          <el-option
            v-for="m in materials"
            :key="m.id"
            :label="`[${m.education_level}·${m.major}·${m.class_name || m.teacher_name || '未填班'}] ${m.title}`"
            :value="m.id"
          />
        </el-select>
        <el-button @click="selectAllForCompare">全选当前列表</el-button>
        <el-button type="primary" :loading="comparing" @click="runCompare">开始聚合比对</el-button>
      </div>

      <div v-if="compareResult" class="compare-body">
        <el-alert
          v-if="compareResult.scope_warning"
          type="warning"
          :title="compareResult.scope_warning"
          show-icon
          :closable="false"
          style="margin-bottom: 12px"
        />
        <el-alert
          v-else
          type="success"
          :title="`全部 ${compareResult.total_materials} 份资料同属考纲域「${compareResult.distinct_scopes[0]}」${compareResult.same_teacher ? '且为同一教师' : ''} · 全部重合 ${compareResult.summary.full_overlap_count} 条 · 多班重合 ${compareResult.summary.partial_overlap_count} 条`"
          show-icon
          :closable="false"
          style="margin-bottom: 12px"
        />

        <!-- 1. 全员共同命中 -->
        <div class="cmp-block common-block">
          <h4>🔥 全部 {{ compareResult.total_materials }} 份共同命中（极高概率必考 · {{ compareResult.summary.full_overlap_count }} 条）</h4>
          <div v-if="compareResult.full_overlap.length" class="cluster-list">
            <div v-for="(it, idx) in compareResult.full_overlap" :key="idx" class="cluster-item">
              <div class="cluster-text">
                <el-tag type="danger" size="small" effect="dark" style="margin-right: 6px">
                  {{ it.hit_count }}/{{ it.total_materials }} 份 ({{ it.hit_rate }}%)
                </el-tag>
                <el-tag v-if="it.is_cross_scope" type="warning" size="small" effect="plain" style="margin-right: 6px">
                  本/专跨层次共同命中
                </el-tag>
                {{ it.text }}
              </div>
              <div class="cluster-tags">
                <el-tag v-for="s in it.sources" :key="s.material_id" size="small" effect="plain">
                  {{ s.education_level }} · {{ s.class_name || s.title }}
                </el-tag>
              </div>
            </div>
          </div>
          <div v-else class="muted-tip">所选全部 {{ compareResult.total_materials }} 份资料暂无 100% 共同命中条目</div>
        </div>

        <!-- 2. 多班部分重合 -->
        <div v-if="compareResult.partial_overlap.length" class="cmp-block" style="margin-top: 12px">
          <h4>⚡ 多班重合重点（2 ~ {{ compareResult.total_materials - 1 }} 份命中 · {{ compareResult.summary.partial_overlap_count }} 条）</h4>
          <div class="cluster-list">
            <div v-for="(it, idx) in compareResult.partial_overlap" :key="idx" class="cluster-item">
              <div class="cluster-text">
                <el-tag type="warning" size="small" effect="light" style="margin-right: 6px">
                  {{ it.hit_count }}/{{ it.total_materials }} 份 ({{ it.hit_rate }}%)
                </el-tag>
                {{ it.text }}
              </div>
              <div class="cluster-tags">
                <el-tag v-for="s in it.sources" :key="s.material_id" size="small" type="info" effect="plain">
                  {{ s.education_level }} · {{ s.class_name || s.title }}
                </el-tag>
              </div>
            </div>
          </div>
        </div>

        <!-- 3. 单份独有（可折叠） -->
        <div class="cmp-block" style="margin-top: 12px">
          <div style="display: flex; justify-content: space-between; align-items: center">
            <h4 style="margin: 0">📌 仅单份资料出现的独有条目（{{ compareResult.summary.unique_count }} 条）</h4>
            <el-button link type="primary" size="small" @click="showUniqueInCompare = !showUniqueInCompare">
              {{ showUniqueInCompare ? '收起' : '展开查看' }}
            </el-button>
          </div>
          <div v-if="showUniqueInCompare" class="cluster-list" style="margin-top: 8px">
            <div v-for="(it, idx) in compareResult.unique_items" :key="idx" class="cluster-item">
              <div class="cluster-text">
                <el-tag size="small" type="info" effect="plain" style="margin-right: 6px">
                  {{ it.sources[0].education_level }} · {{ it.sources[0].class_name || it.sources[0].title }}
                </el-tag>
                {{ it.text }}
              </div>
            </div>
          </div>
        </div>
      </div>
    </el-dialog>
  </div>
</template>

<style scoped>
.community-page {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.page-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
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

.head-actions {
  display: flex;
  gap: 10px;
}

.main-card {
  border-color: var(--er-border);
  border-radius: 10px;
}

.filter-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 16px;
}

.mat-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.mat-card {
  background: var(--er-bg);
  border: 1px solid var(--er-border);
  border-radius: 10px;
  padding: 16px 18px;
}

.mat-card.is-folded {
  opacity: 0.72;
  border-style: dashed;
}

.mat-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
}

.mat-title-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.mat-title-row h3 {
  margin: 0;
  font-size: 16px;
  color: var(--er-primary);
  cursor: pointer;
}

.mat-title-row h3:hover {
  text-decoration: underline;
}

.mat-actions {
  display: flex;
  gap: 6px;
}

.scope-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin: 8px 0;
}

.scope-pill {
  font-size: 12px;
  padding: 2px 8px;
  border-radius: 4px;
  background: #fff;
  border: 1px solid var(--er-border);
  color: var(--er-text);
}

.scope-pill.scope-key {
  background: var(--er-primary-soft);
  border-color: #cbd9ee;
  color: var(--er-primary);
  font-weight: 600;
}

.meta-chip {
  font-size: 12px;
  color: var(--er-muted);
}

.mat-preview {
  margin: 6px 0 0;
  font-size: 13px;
  color: var(--er-muted);
  white-space: pre-line;
}

.drawer-head h2 {
  margin: 0 0 8px;
  font-size: 19px;
  color: var(--er-primary);
}

.conf-box {
  background: #fff4ed;
  border-left: 3px solid var(--er-warn);
  padding: 8px 10px;
  border-radius: 4px;
  font-size: 12px;
  margin: 8px 0;
}

.conf-pill {
  display: inline-block;
  margin-left: 8px;
  color: #7c3a14;
}

.drawer-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 12px 0;
}

.md-reader {
  background: var(--er-bg);
  border: 1px solid var(--er-border);
  border-radius: 8px;
  padding: 16px 18px;
  max-height: 420px;
  overflow-y: auto;
  font-size: 14px;
}

.md-reader :deep(.md-h) {
  margin: 12px 0 6px;
  color: var(--er-primary);
}

.md-reader :deep(.md-p) {
  margin: 0 0 6px;
}

.md-reader :deep(.md-li) {
  margin: 2px 0 2px 8px;
}

.md-reader :deep(.md-quote) {
  margin: 6px 0;
  padding: 6px 10px;
  border-left: 3px solid var(--er-primary);
  background: var(--er-primary-soft);
  font-size: 13px;
}

.md-reader :deep(.md-table) {
  width: 100%;
  border-collapse: collapse;
  margin: 8px 0;
  background: #fff;
  font-size: 13px;
}

.md-reader :deep(.md-table th),
.md-reader :deep(.md-table td) {
  border: 1px solid var(--er-border);
  padding: 5px 8px;
}

.comment-editor {
  margin-bottom: 14px;
}

.editor-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}

.reply-hint {
  font-size: 12px;
  color: var(--er-primary);
}

.comment-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.comment-item {
  background: var(--er-bg);
  border: 1px solid var(--er-border);
  border-radius: 8px;
  padding: 10px 12px;
}

.c-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 4px;
}

.c-author {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
}

.c-body {
  font-size: 13px;
  color: var(--er-text);
  white-space: pre-wrap;
}

.reply-list {
  margin-top: 8px;
  padding-left: 14px;
  border-left: 2px solid var(--er-border);
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.reply-item {
  background: #fff;
  border-radius: 6px;
  padding: 8px 10px;
}

.compare-picker {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 16px;
}

.cmp-block {
  background: var(--er-bg);
  border: 1px solid var(--er-border);
  border-radius: 8px;
  padding: 12px 14px;
}

.cmp-block.common-block {
  background: #fff4ed;
  border-color: #f3ccb3;
}

.cmp-block h4 {
  margin: 0 0 8px;
  font-size: 14px;
  color: var(--er-primary);
}

.cmp-block ul {
  margin: 0;
  padding-left: 18px;
  font-size: 13px;
}

.cmp-block li {
  margin-bottom: 6px;
}

.muted-tip {
  font-size: 13px;
  color: var(--er-muted);
}

.cluster-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.cluster-item {
  background: #fff;
  border: 1px solid var(--er-border);
  border-radius: 6px;
  padding: 8px 10px;
}

.cluster-text {
  font-size: 13px;
  color: var(--er-text);
  margin-bottom: 4px;
}

.cluster-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
</style>
