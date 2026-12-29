<script setup>
import { computed, ref, watch } from 'vue'
import { Star, StarFilled } from '@element-plus/icons-vue'
import { renderMarkdown } from '@/utils/markdown'

const props = defineProps({
  question: { type: Object, required: true },
  index: { type: Number, default: 1 },
  mode: { type: String, default: 'practice' }, // practice / exam / review
  modelValue: { type: [String, Array, Boolean, Number, Object, null], default: null },
  result: { type: Object, default: null }, // { is_correct, needs_self_eval, correct_answer, explanation }
  checking: { type: Boolean, default: false },
})

const emit = defineEmits(['update:modelValue', 'check', 'self-eval', 'toggle-favorite'])

const TYPE_LABELS = {
  single: '单选题',
  multi: '多选题',
  judge: '判断题',
  blank: '填空题',
  subjective: '简答 / 计算题',
}

const SYMBOLS = ['→', '≥', '≤', '×', '÷', '²', '³', '∑', '≈', '≠']

const showHint = ref(false)
const blankInputs = ref([])

// 当切换到新题目时同步多空输入数组
watch(
  () => [props.question.id, props.modelValue],
  () => {
    showHint.value = false
    if (props.question.type === 'blank') {
      const count = Math.max(1, props.question.blank_count || 1)
      const current = Array.isArray(props.modelValue) ? props.modelValue : []
      blankInputs.value = Array.from({ length: count }, (_, idx) => current[idx] || '')
    }
  },
  { immediate: true },
)

const isLocked = computed(() => props.mode === 'review' || (props.mode === 'practice' && Boolean(props.result)))

const stemHtml = computed(() => renderMarkdown(props.question.stem))
const explanationHtml = computed(() => renderMarkdown(props.result?.explanation || ''))

function optionLetter(opt, idx) {
  const m = String(opt).match(/^([A-H])\s*[.．、)）]/)
  return m ? m[1] : String.fromCharCode(65 + idx)
}

function optionBody(opt) {
  return String(opt).replace(/^[A-H]\s*[.．、)）]\s*/, '')
}

function isOptionSelected(letter) {
  if (props.question.type === 'single') return props.modelValue === letter
  if (props.question.type === 'multi') return Array.isArray(props.modelValue) && props.modelValue.includes(letter)
  return false
}

function selectOption(letter) {
  if (isLocked.value) return
  if (props.question.type === 'single') {
    emit('update:modelValue', props.modelValue === letter ? null : letter)
  } else if (props.question.type === 'multi') {
    const prev = Array.isArray(props.modelValue) ? [...props.modelValue] : []
    const pos = prev.indexOf(letter)
    if (pos >= 0) prev.splice(pos, 1)
    else prev.push(letter)
    prev.sort()
    emit('update:modelValue', prev)
  }
}

function selectJudge(val) {
  if (isLocked.value) return
  emit('update:modelValue', props.modelValue === val ? null : val)
}

function updateBlank(idx, val) {
  blankInputs.value[idx] = val
  emit('update:modelValue', [...blankInputs.value])
}

function appendSymbol(sym) {
  if (isLocked.value) return
  emit('update:modelValue', `${props.modelValue || ''}${sym}`)
}

function optionStateClass(letter) {
  const classes = []
  const selected = isOptionSelected(letter)
  if (selected) classes.push('is-selected')

  if (props.result && props.result.correct_answer != null) {
    const ans = props.result.correct_answer
    const correctSet = Array.isArray(ans) ? ans.map((x) => String(x).toUpperCase()) : [String(ans).toUpperCase()]
    if (correctSet.includes(letter)) {
      classes.push('is-correct')
    } else if (selected) {
      classes.push('is-wrong')
    }
  }
  return classes
}

function formatCorrectAnswer(ans) {
  if (ans === null || ans === undefined || ans === '') return '（暂无标准答案）'
  if (props.question.type === 'judge') return ans === true ? '正确 (√)' : '错误 (×)'
  if (Array.isArray(ans)) {
    if (props.question.type === 'blank') {
      return ans.map((slot, i) => `(${i + 1}) ${Array.isArray(slot) ? slot.join(' / ') : slot}`).join('； ')
    }
    return ans.join('')
  }
  return String(ans)
}

const correctAnswerHtml = computed(() => {
  if (!props.result) return ''
  const raw = formatCorrectAnswer(props.result.correct_answer)
  return props.question.type === 'subjective' ? renderMarkdown(raw) : raw
})
</script>

<template>
  <article class="q-card">
    <header class="q-head">
      <div class="q-badges">
        <span class="q-index">第 {{ props.index }} 题</span>
        <el-tag size="small" effect="plain">{{ TYPE_LABELS[props.question.type] || props.question.type }}</el-tag>
        <span v-if="props.question.source_badge" class="source-badge">
          {{ props.question.source_badge }}
        </span>
        <span
          v-if="props.question.importance_label"
          class="imp-badge"
          :class="`imp-${props.question.importance_tier || 'normal'}`"
          :title="`重要度得分 ${props.question.importance_score}`"
        >
          {{ props.question.importance_label }}
        </span>
        <span v-if="props.question.origin === 'ai_variant'" class="ai-badge">AI 自创变式</span>
      </div>

      <el-button
        link
        :type="props.question.is_favorited ? 'warning' : 'info'"
        size="small"
        @click="emit('toggle-favorite', props.question)"
      >
        <el-icon style="margin-right: 4px">
          <StarFilled v-if="props.question.is_favorited" />
          <Star v-else />
        </el-icon>
        {{ props.question.is_favorited ? '已收藏' : '收藏' }}
      </el-button>
    </header>

    <div class="q-stem" v-html="stemHtml" />

    <!-- 单选 / 多选 -->
    <div v-if="props.question.type === 'single' || props.question.type === 'multi'" class="options-list">
      <button
        v-for="(opt, idx) in props.question.options"
        :key="idx"
        type="button"
        class="option-item"
        :class="optionStateClass(optionLetter(opt, idx))"
        :disabled="isLocked"
        @click="selectOption(optionLetter(opt, idx))"
      >
        <span class="opt-letter">{{ optionLetter(opt, idx) }}</span>
        <span class="opt-text">{{ optionBody(opt) }}</span>
      </button>
    </div>

    <!-- 判断题 -->
    <div v-else-if="props.question.type === 'judge'" class="judge-row">
      <button
        type="button"
        class="option-item judge-btn"
        :class="{
          'is-selected': props.modelValue === true,
          'is-correct': props.result && props.result.correct_answer === true,
          'is-wrong': props.result && props.modelValue === true && props.result.correct_answer === false,
        }"
        :disabled="isLocked"
        @click="selectJudge(true)"
      >
        <span class="opt-letter">✓</span>
        <span class="opt-text">正确</span>
      </button>
      <button
        type="button"
        class="option-item judge-btn"
        :class="{
          'is-selected': props.modelValue === false,
          'is-correct': props.result && props.result.correct_answer === false,
          'is-wrong': props.result && props.modelValue === false && props.result.correct_answer === true,
        }"
        :disabled="isLocked"
        @click="selectJudge(false)"
      >
        <span class="opt-letter">✕</span>
        <span class="opt-text">错误</span>
      </button>
    </div>

    <!-- 填空题 -->
    <div v-else-if="props.question.type === 'blank'" class="blank-list">
      <div v-for="(_, idx) in blankInputs" :key="idx" class="blank-row">
        <span class="blank-label">第 {{ idx + 1 }} 空：</span>
        <el-input
          :model-value="blankInputs[idx]"
          :disabled="isLocked"
          placeholder="请输入答案（自动忽略首尾空格与大小写）"
          @update:model-value="(val) => updateBlank(idx, val)"
        />
      </div>
    </div>

    <!-- 简答 / 计算题 -->
    <div v-else class="subjective-box">
      <div v-if="!isLocked" class="symbol-bar">
        <span class="symbol-tip">快捷符号：</span>
        <button
          v-for="sym in SYMBOLS"
          :key="sym"
          type="button"
          class="sym-btn"
          @click="appendSymbol(sym)"
        >
          {{ sym }}
        </button>
      </div>
      <el-input
        type="textarea"
        :rows="4"
        :disabled="isLocked"
        :model-value="props.modelValue || ''"
        placeholder="在此写下你的解题步骤或要点..."
        @update:model-value="(val) => emit('update:modelValue', val)"
      />
    </div>

    <!-- 思路点拨（作答前可折叠） -->
    <div v-if="props.question.hint" class="hint-wrap">
      <el-button link type="primary" size="small" @click="showHint = !showHint">
        {{ showHint ? '收起思路点拨' : '💡 查看思路点拨（不剧透答案）' }}
      </el-button>
      <div v-if="showHint" class="hint-box">{{ props.question.hint }}</div>
    </div>

    <!-- 练习模式核对按钮 -->
    <div v-if="props.mode === 'practice' && !props.result" class="check-row">
      <el-button type="primary" :loading="props.checking" @click="emit('check')">
        核对本题
      </el-button>
    </div>

    <!-- 批改结果与解析区 -->
    <div v-if="props.result" class="result-panel" :class="props.result.is_correct === true ? 'res-ok' : props.result.is_correct === false ? 'res-err' : 'res-pending'">
      <div class="res-status">
        <strong v-if="props.result.is_correct === true">✓ 回答正确</strong>
        <strong v-else-if="props.result.is_correct === false">✕ 回答有误（已自动记入错题本）</strong>
        <strong v-else>📝 请对照下方参考答案进行自评</strong>

        <span v-if="props.result.wrong_book_mastered" class="eb-tip">🎉 错题已完成全部复习阶段，自动移出错题本！</span>
        <span v-else-if="props.result.wrong_book_stage != null && props.result.is_correct === true" class="eb-tip">
          📈 错题复习进度推进至阶段 {{ props.result.wrong_book_stage }}/5
        </span>
      </div>

      <div class="res-block">
        <div class="res-label">参考答案</div>
        <div v-if="props.question.type === 'subjective'" class="res-content" v-html="correctAnswerHtml" />
        <div v-else class="res-content ans-strong">{{ correctAnswerHtml }}</div>
      </div>

      <div v-if="props.result.explanation" class="res-block">
        <div class="res-label">详细解析</div>
        <div class="res-content" v-html="explanationHtml" />
      </div>

      <!-- 主观题自评按钮 -->
      <div v-if="props.question.type === 'subjective'" class="self-eval-row">
        <span class="self-eval-tip">自评结果：</span>
        <el-button
          size="small"
          :type="props.result.is_correct === true ? 'success' : 'default'"
          @click="emit('self-eval', true)"
        >
          ✓ 我做对了
        </el-button>
        <el-button
          size="small"
          :type="props.result.is_correct === false ? 'danger' : 'default'"
          @click="emit('self-eval', false)"
        >
          ✕ 我做错了（加入错题）
        </el-button>
      </div>
    </div>
  </article>
</template>

<style scoped>
.q-card {
  background: var(--er-card);
  border: 1px solid var(--er-border);
  border-radius: 10px;
  padding: 20px 24px;
}

.q-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 14px;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--er-bg);
}

.q-badges {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.q-index {
  font-weight: 700;
  color: var(--er-primary);
  font-size: 15px;
}

.source-badge {
  font-size: 12px;
  color: var(--er-primary);
  background: var(--er-primary-soft);
  padding: 2px 8px;
  border-radius: 4px;
}

.ai-badge {
  font-size: 12px;
  color: #2a7b62;
  background: #ecfdf5;
  padding: 2px 8px;
  border-radius: 4px;
}

.imp-badge {
  font-size: 12px;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 4px;
}

.imp-badge.imp-must {
  background: #fdf2f2;
  color: var(--er-danger);
  border: 1px solid #f5c6c6;
}

.imp-badge.imp-high {
  background: #fff4ed;
  color: var(--er-warn);
  border: 1px solid #f4cfb8;
}

.imp-badge.imp-normal,
.imp-badge.imp-ref {
  background: var(--er-primary-soft);
  color: var(--er-primary);
}

.q-stem {
  font-size: 15px;
  color: var(--er-text);
  margin-bottom: 16px;
}

.options-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.judge-row {
  display: grid;
  grid-template-columns: repeat(2, minmax(140px, 220px));
  gap: 12px;
}

.option-item {
  width: 100%;
  text-align: left;
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 12px 14px;
  background: var(--er-bg);
  border: 1px solid var(--er-border);
  border-radius: 8px;
  cursor: pointer;
  font-size: 14px;
  color: var(--er-text);
  transition: all 0.15s ease;
}

.option-item:hover:not(:disabled) {
  border-color: var(--er-primary);
  background: var(--er-primary-soft);
}

.option-item:disabled {
  cursor: default;
}

.opt-letter {
  flex-shrink: 0;
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background: #fff;
  border: 1px solid var(--er-border);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-weight: 700;
  font-size: 12px;
  color: var(--er-primary);
}

.option-item.is-selected {
  border-color: var(--er-primary);
  background: var(--er-primary-soft);
}

.option-item.is-selected .opt-letter {
  background: var(--er-primary);
  border-color: var(--er-primary);
  color: #fff;
}

.option-item.is-correct {
  border-color: var(--er-success);
  background: #ebf7f0;
}

.option-item.is-correct .opt-letter {
  background: var(--er-success);
  border-color: var(--er-success);
  color: #fff;
}

.option-item.is-wrong {
  border-color: var(--er-danger);
  background: #fdf2f2;
}

.option-item.is-wrong .opt-letter {
  background: var(--er-danger);
  border-color: var(--er-danger);
  color: #fff;
}

.blank-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.blank-row {
  display: flex;
  align-items: center;
  gap: 10px;
}

.blank-label {
  white-space: nowrap;
  font-size: 13px;
  color: var(--er-muted);
}

.symbol-bar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 8px;
}

.symbol-tip {
  font-size: 12px;
  color: var(--er-muted);
}

.sym-btn {
  padding: 2px 8px;
  font-size: 13px;
  background: var(--er-bg);
  border: 1px solid var(--er-border);
  border-radius: 4px;
  cursor: pointer;
}

.sym-btn:hover {
  border-color: var(--er-primary);
  color: var(--er-primary);
}

.hint-wrap {
  margin-top: 12px;
}

.hint-box {
  margin-top: 6px;
  padding: 10px 12px;
  background: #fff4ed;
  border-left: 3px solid var(--er-warn);
  border-radius: 4px;
  font-size: 13px;
  color: #7c3a14;
}

.check-row {
  margin-top: 16px;
}

.result-panel {
  margin-top: 16px;
  padding: 14px 16px;
  border-radius: 8px;
  border-left: 4px solid var(--er-primary);
  background: var(--er-bg);
}

.result-panel.res-ok {
  border-left-color: var(--er-success);
  background: #ebf7f0;
}

.result-panel.res-err {
  border-left-color: var(--er-danger);
  background: #fdf2f2;
}

.result-panel.res-pending {
  border-left-color: var(--er-warn);
  background: #fff4ed;
}

.res-status {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
  margin-bottom: 10px;
  font-size: 14px;
}

.eb-tip {
  font-size: 12px;
  color: var(--er-success);
}

.res-block {
  margin-top: 8px;
}

.res-label {
  font-size: 12px;
  font-weight: 700;
  color: var(--er-muted);
  margin-bottom: 2px;
}

.res-content {
  font-size: 14px;
}

.ans-strong {
  font-weight: 700;
  color: var(--er-primary);
}

.self-eval-row {
  margin-top: 12px;
  padding-top: 10px;
  border-top: 1px dashed rgba(0, 0, 0, 0.1);
  display: flex;
  align-items: center;
  gap: 8px;
}

.self-eval-tip {
  font-size: 13px;
  color: var(--er-muted);
}

/* Markdown 表格与代码样式 */
.q-card :deep(.md-p) {
  margin: 0 0 6px;
}

.q-card :deep(.md-gap) {
  height: 6px;
}

.q-card :deep(.md-table-wrap) {
  overflow-x: auto;
  margin: 10px 0;
}

.q-card :deep(.md-table) {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
  background: #fff;
}

.q-card :deep(.md-table th),
.q-card :deep(.md-table td) {
  border: 1px solid var(--er-border);
  padding: 6px 10px;
  text-align: left;
}

.q-card :deep(.md-table th) {
  background: var(--er-primary-soft);
  color: var(--er-primary);
  font-weight: 600;
}

.q-card :deep(.md-code) {
  background: #f4f6fa;
  border: 1px solid #d8e1ee;
  border-radius: 6px;
  padding: 10px 12px;
  overflow-x: auto;
  font-size: 13px;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
}
</style>
