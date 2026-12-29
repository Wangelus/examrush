"""100% 离线单文件 HTML 刷题包生成器（对齐 personalized-study-guide-builder v3 规范）。

亮点特性：
1. 零外部 CDN：全部 CSS / JS / 题目 JSON 封进单个 .html 文件，发到手机断网双击即刷；
2. 学术纸感风格（#FAF9F6 + 靛蓝 #2B4C7E + 森林绿 #2F7D57 + 暗砖红 #B83B3B）；
3. 支持练习模式（逐题即时纠错）与测验模式（整卷交卷统一批改）自由切换；
4. 按精细题源筛选 + 按状态筛选（全部 / 未作答 / 本次错题 / 已标疑问）；
5. 完整保留本地错题闭环（localStorage 按科目隔离）、A4 打印排版（含打印答案开关）与一键导出 Markdown 答卷给 AI 深度讲解；
6. 题目数据以 `const QUESTIONS = [...]` 嵌入，支持再导入回 ExamRush 实现双向闭环。
"""
from datetime import datetime
import html
import json

from ..models import Question, Subject


def _to_skill_question(q: Question, idx: int) -> dict:
    return {
        "id": f"Q{idx}",
        "chapterId": q.chapter or "all",
        "type": q.type,
        "sourceGroup": q.source_group or "默认题库",
        "sourceBadge": q.source_badge or f"{q.source_group or '题库'} · 第{idx}题",
        "sourceCategory": "variant" if q.origin == "ai_variant" else "original",
        "stem": q.stem,
        "options": q.options or [],
        "answer": q.answer,
        "hint": q.hint or "",
        "explanation": q.explanation or "",
        "difficulty": q.difficulty or 2,
    }


def render_offline_quiz_html(subject: Subject, questions: list[Question]) -> str:
    """将科目与已发布题目列表渲染为 100% 离线单文件 HTML 字符串。"""
    return render_custom_offline_html(
        title=subject.name,
        description=subject.description or "由 ExamRush 期末冲刺刷题系统导出的 100% 离线单文件刷题包",
        storage_key=f"examrush_offline_subject_{subject.id}_v1",
        questions=questions,
    )


def render_questions_markdown(title: str, description: str, questions: list[Question]) -> str:
    """将任意题目集合导出为结构化 Markdown 复习讲义（含题源、选项、标准答案与解析）。"""
    type_names = {
        "single": "单选题",
        "multi": "多选题",
        "judge": "判断题",
        "blank": "填空题",
        "subjective": "简答/计算题",
    }
    exported_at = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = [
        f"# 《{title}》复习题库导出（Markdown）",
        "",
        f"> {description} ｜ 共 {len(questions)} 题 ｜ 导出时间：{exported_at}",
        "",
        "---",
        "",
    ]
    for idx, q in enumerate(questions, start=1):
        tname = type_names.get(q.type, q.type)
        badge = q.source_badge or q.source_group or "题库"
        lines.append(f"### {idx}. [{tname}]（{badge}）")
        lines.append("")
        lines.append(q.stem.strip())
        if q.options:
            lines.append("")
            for opt in q.options:
                lines.append(f"- {opt}")
        ans = q.answer
        if q.type == "judge":
            ans_str = "正确 (√)" if ans is True else "错误 (×)" if ans is False else "（暂无）"
        elif isinstance(ans, list):
            if q.type == "blank":
                ans_str = "；".join(" / ".join(s) if isinstance(s, list) else str(s) for s in ans)
            else:
                ans_str = "".join(str(x) for x in ans)
        else:
            ans_str = str(ans) if ans not in (None, "") else "（暂无）"
        lines.append("")
        lines.append(f"**【参考答案】** {ans_str}")
        if q.explanation:
            lines.append("")
            lines.append(f"**【详细解析】** {q.explanation.strip()}")
        lines.append("")
        lines.append("---")
        lines.append("")
    return "\n".join(lines)


def render_custom_offline_html(
    title: str,
    description: str,
    storage_key: str,
    questions: list[Question],
) -> str:
    """将任意题目集合（科目/错题本/收藏夹/高频必考）渲染为 100% 离线单文件 HTML。"""
    title_safe = html.escape(title)
    desc_safe = html.escape(description)
    exported_at = datetime.now().strftime("%Y-%m-%d %H:%M")

    payload = [_to_skill_question(q, idx) for idx, q in enumerate(questions, start=1)]
    # 防止题目文本里包含 "</script>" 提前闭合 script 标签（XSS 安全转义）
    questions_json = json.dumps(payload, ensure_ascii=False, indent=2).replace("</", "<\\/")

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>《{title_safe}》离线交互刷题包 · ExamRush</title>
<style>
  :root {{
    --bg: #FAF9F6; --card: #FFFFFF; --border: #E6E2D8;
    --primary: #2B4C7E; --primary-soft: #EEF3FA;
    --warn: #C25E28; --warn-soft: #FFF4ED;
    --danger: #B83B3B; --danger-soft: #FDF2F2;
    --ok: #2F7D57; --ok-soft: #EBF7F0;
    --variant: #2A7B62; --variant-soft: #ECFDF5;
    --text: #1F2937; --muted: #6B7280;
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif; background: var(--bg); color: var(--text); line-height: 1.65; }}
  .wrap {{ max-width: 980px; margin: 0 auto; padding: 24px 16px 64px; }}
  .hero {{ background: var(--card); border: 1px solid var(--border); border-left: 5px solid var(--primary); border-radius: 10px; padding: 22px 26px; margin-bottom: 18px; }}
  .hero h1 {{ margin: 0 0 6px; font-size: 24px; color: var(--primary); }}
  .hero p {{ margin: 0; font-size: 13px; color: var(--muted); }}
  .toolbar {{ position: sticky; top: 0; z-index: 50; background: rgba(250,249,246,0.95); backdrop-filter: blur(6px); border: 1px solid var(--border); border-radius: 10px; padding: 12px 14px; margin-bottom: 18px; display: flex; flex-wrap: wrap; gap: 8px; align-items: center; justify-content: space-between; }}
  .row {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }}
  .btn {{ border: 1px solid var(--border); background: var(--card); color: var(--text); padding: 6px 12px; border-radius: 6px; cursor: pointer; font-size: 13px; }}
  .btn:hover {{ border-color: var(--primary); color: var(--primary); }}
  .btn.active, .btn.primary {{ background: var(--primary); border-color: var(--primary); color: #fff; }}
  .btn.ok {{ background: var(--ok); border-color: var(--ok); color: #fff; }}
  .btn.danger {{ background: var(--danger); border-color: var(--danger); color: #fff; }}
  .pill {{ font-size: 12px; padding: 3px 10px; border-radius: 999px; border: 1px solid var(--border); background: var(--card); cursor: pointer; }}
  .pill.active {{ background: var(--primary); border-color: var(--primary); color: #fff; }}
  .stats-bar {{ background: var(--primary-soft); border: 1px solid #d5e1f2; border-radius: 8px; padding: 10px 14px; margin-bottom: 16px; font-size: 13px; display: flex; flex-wrap: wrap; gap: 16px; align-items: center; }}
  .q-card {{ background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 18px 22px; margin-bottom: 14px; break-inside: avoid; }}
  .q-head {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px; padding-bottom: 8px; margin-bottom: 12px; border-bottom: 1px solid var(--bg); }}
  .badge {{ font-size: 12px; padding: 2px 8px; border-radius: 4px; background: var(--primary-soft); color: var(--primary); }}
  .badge.variant {{ background: var(--variant-soft); color: var(--variant); }}
  .badge.type {{ background: var(--bg); color: var(--muted); border: 1px solid var(--border); }}
  .stem {{ font-size: 15px; margin-bottom: 12px; }}
  .opt {{ display: flex; gap: 10px; width: 100%; text-align: left; padding: 10px 12px; margin-bottom: 8px; border: 1px solid var(--border); border-radius: 8px; background: var(--bg); cursor: pointer; font-size: 14px; }}
  .opt.selected {{ border-color: var(--primary); background: var(--primary-soft); }}
  .opt.correct {{ border-color: var(--ok); background: var(--ok-soft); }}
  .opt.wrong {{ border-color: var(--danger); background: var(--danger-soft); }}
  .opt-k {{ width: 22px; height: 22px; border-radius: 50%; background: #fff; border: 1px solid var(--border); display: inline-flex; align-items: center; justify-content: center; font-weight: 700; font-size: 12px; flex-shrink: 0; color: var(--primary); }}
  input.blank-inp, textarea.sub-inp {{ width: 100%; padding: 8px 10px; border: 1px solid var(--border); border-radius: 6px; font-size: 14px; font-family: inherit; margin-bottom: 8px; }}
  .ans-box {{ margin-top: 12px; padding: 12px 14px; border-radius: 8px; border-left: 4px solid var(--primary); background: var(--bg); font-size: 14px; }}
  .ans-box.ok {{ border-left-color: var(--ok); background: var(--ok-soft); }}
  .ans-box.err {{ border-left-color: var(--danger); background: var(--danger-soft); }}
  .ans-box.pending {{ border-left-color: var(--warn); background: var(--warn-soft); }}
  .hint-box {{ margin-top: 8px; padding: 8px 12px; background: var(--warn-soft); border-left: 3px solid var(--warn); border-radius: 4px; font-size: 13px; color: #7C3A14; }}
  table.md-tbl {{ width: 100%; border-collapse: collapse; margin: 8px 0; font-size: 13px; }}
  table.md-tbl th, table.md-tbl td {{ border: 1px solid var(--border); padding: 5px 8px; text-align: left; }}
  table.md-tbl th {{ background: var(--primary-soft); color: var(--primary); }}
  pre.md-pre {{ background: #F4F6FA; border: 1px solid #D8E1EE; border-radius: 6px; padding: 8px 10px; overflow-x: auto; font-size: 13px; }}
  .modal-bg {{ position: fixed; inset: 0; background: rgba(0,0,0,0.45); display: none; align-items: center; justify-content: center; z-index: 200; padding: 16px; }}
  .modal-bg.open {{ display: flex; }}
  .modal {{ background: var(--card); border-radius: 10px; max-width: 720px; width: 100%; padding: 20px; max-height: 85vh; overflow: auto; }}
  .print-lines {{ display: none; }}
  @media print {{
    .no-print {{ display: none !important; }}
    body {{ background: #fff; }}
    .q-card {{ border: 1px solid #ccc; box-shadow: none; }}
    body:not(.print-with-answers) .ans-box {{ display: none !important; }}
    body.print-with-answers .ans-box {{ display: block !important; }}
    .sub-inp:placeholder-shown {{ display: none; }}
    .sub-inp:placeholder-shown + .print-lines {{ display: block; margin-top: 8px; }}
    .print-line {{ border-bottom: 1px dashed #aaa; height: 24px; }}
  }}
</style>
</head>
<body>
<div class="wrap">
  <header class="hero">
    <h1>《{title_safe}》离线交互刷题包</h1>
    <p>{desc_safe} · 共 {len(payload)} 题 · 导出时间：{exported_at} · 100% 离线单文件</p>
  </header>

  <div class="toolbar no-print">
    <div class="row">
      <button class="btn active" id="mode-practice" onclick="setMode('practice')">⚡ 练习模式（逐题纠错）</button>
      <button class="btn" id="mode-exam" onclick="setMode('exam')">📝 测验模式（整卷批改）</button>
      <button class="btn primary" id="btn-submit-exam" style="display:none" onclick="submitExam()">📤 交卷并批改</button>
    </div>
    <div class="row">
      <label style="font-size:12px;cursor:pointer"><input type="checkbox" onchange="document.body.classList.toggle('print-with-answers', this.checked)" /> 打印含答案</label>
      <button class="btn" onclick="window.print()">🖨️ 打印</button>
      <button class="btn" onclick="openExportModal()">📤 导出给 AI 复盘</button>
      <button class="btn" onclick="resetAll()">🗑️ 重置</button>
    </div>
    <div class="row" id="source-filters" style="width:100%"></div>
    <div class="row" id="status-filters" style="width:100%"></div>
  </div>

  <div class="stats-bar" id="stats-bar"></div>
  <main id="quiz-root"></main>
</div>

<div class="modal-bg no-print" id="export-modal">
  <div class="modal">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">
      <strong style="font-size:16px;color:var(--primary)">📤 导出结构化 Markdown 答卷给 AI 深度讲解</strong>
      <button class="btn" onclick="closeExportModal()">关闭</button>
    </div>
    <div class="row" style="margin-bottom:10px">
      <button class="pill active" id="exp-wrong" onclick="buildExport('wrong')">仅导出本次错题 + 疑问（推荐）</button>
      <button class="pill" id="exp-all" onclick="buildExport('all')">导出全部题目</button>
    </div>
    <textarea id="export-text" rows="12" style="width:100%;font-family:monospace;font-size:12px;padding:10px;border:1px solid var(--border);border-radius:6px"></textarea>
    <div class="row" style="margin-top:10px;justify-content:flex-end">
      <button class="btn primary" onclick="copyExport()">📋 一键复制</button>
      <button class="btn" onclick="downloadExport()">💾 下载 .md 文件</button>
    </div>
  </div>
</div>

<script>
const COURSE_NAME = {json.dumps(title, ensure_ascii=False)};
const STORAGE_KEY = {json.dumps(storage_key, ensure_ascii=False)};
const QUESTIONS = {questions_json};

const TYPE_NAME = {{ single: '单选题', multi: '多选题', judge: '判断题', blank: '填空题', subjective: '简答/计算题' }};

let state = loadState();
let filterSource = 'ALL';
let filterStatus = 'ALL';

function defaultState() {{
  return {{ mode: 'practice', examSubmitted: false, answers: {{}}, checked: {{}}, selfEval: {{}}, mistakes: {{}}, doubts: {{}} }};
}}
function loadState() {{
  try {{ return Object.assign(defaultState(), JSON.parse(localStorage.getItem(STORAGE_KEY) || '{{}}')); }}
  catch {{ return defaultState(); }}
}}
function saveState() {{ localStorage.setItem(STORAGE_KEY, JSON.stringify(state)); }}

function esc(s) {{
  return String(s ?? '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}}
function md(raw) {{
  if (!raw) return '';
  const lines = String(raw).replace(/\\r\\n/g,'\\n').split('\\n');
  let out = [], i = 0;
  while (i < lines.length) {{
    const l = lines[i];
    if (l.trim().startsWith('|') && i + 1 < lines.length && /^\\|(?:\\s*:?-{3,}:?\\s*\\|)+$/.test(lines[i+1].trim())) {{
      const splitR = (r) => r.trim().replace(/^\\|/,'').replace(/\\|$/,'').split('|').map(c => esc(c.trim()));
      const h = splitR(l); i += 2; const rows = [];
      while (i < lines.length && lines[i].trim().startsWith('|')) {{ rows.push(splitR(lines[i])); i++; }}
      out.push('<table class="md-tbl"><thead><tr>' + h.map(x=>'<th>'+x+'</th>').join('') + '</tr></thead><tbody>' + rows.map(r=>'<tr>'+r.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('') + '</tbody></table>');
      continue;
    }}
    if (/^\\s{{2,}}\\S/.test(l) || /^(semaphore |Process )/.test(l.trim())) {{
      const buf = [];
      while (i < lines.length && (/^\\s{{2,}}\\S/.test(lines[i]) || /^(semaphore |Process |\\}})/.test(lines[i].trim()))) {{ buf.push(esc(lines[i])); i++; }}
      out.push('<pre class="md-pre"><code>' + buf.join('\\n') + '</code></pre>');
      continue;
    }}
    out.push(l.trim() ? '<div style="margin-bottom:4px">' + esc(l).replace(/\\*\\*([^*]+)\\*\\*/g,'<strong>$1</strong>') + '</div>' : '<div style="height:6px"></div>');
    i++;
  }}
  return out.join('');
}}

function normTxt(s) {{
  return String(s || '').trim().replace(/[\\uFF01-\\uFF5E]/g, c => String.fromCharCode(c.charCodeAt(0) - 0xFEE0)).replace(/\\s+/g, ' ').toLowerCase();
}}

function gradeQ(q, ua) {{
  if (q.type === 'subjective' || q.answer === null || q.answer === undefined || q.answer === '') return null;
  if (ua === undefined || ua === null || ua === '' || (Array.isArray(ua) && !ua.length)) return false;
  if (q.type === 'single') return String(ua).toUpperCase() === String(q.answer).toUpperCase();
  if (q.type === 'multi') {{
    const exp = (Array.isArray(q.answer) ? q.answer : String(q.answer).split('')).map(x=>String(x).toUpperCase()).sort().join('');
    const usr = (Array.isArray(ua) ? ua : String(ua).split('')).map(x=>String(x).toUpperCase()).sort().join('');
    return exp === usr;
  }}
  if (q.type === 'judge') return Boolean(ua) === Boolean(q.answer);
  if (q.type === 'blank') {{
    const slots = Array.isArray(q.answer) ? q.answer.map(s => Array.isArray(s) ? s : [s]) : [[q.answer]];
    const usr = Array.isArray(ua) ? ua : [ua];
    if (usr.length !== slots.length) return false;
    return slots.every((choices, idx) => choices.map(normTxt).includes(normTxt(usr[idx])));
  }}
  return null;
}}

function isAnswered(q) {{
  const v = state.answers[q.id];
  if (v === undefined || v === null || v === '') return false;
  if (Array.isArray(v)) return v.some(x => String(x || '').trim() !== '');
  return true;
}}

function setMode(m) {{
  state.mode = m;
  saveState();
  render();
}}

function selectOpt(qid, letter, isMulti) {{
  if (state.mode === 'practice' && state.checked[qid]) return;
  if (state.mode === 'exam' && state.examSubmitted) return;
  if (!isMulti) {{
    state.answers[qid] = state.answers[qid] === letter ? null : letter;
  }} else {{
    const cur = Array.isArray(state.answers[qid]) ? [...state.answers[qid]] : [];
    const idx = cur.indexOf(letter);
    if (idx >= 0) cur.splice(idx, 1); else cur.push(letter);
    state.answers[qid] = cur.sort();
  }}
  saveState();
  render();
}}

function selectJudge(qid, val) {{
  if (state.mode === 'practice' && state.checked[qid]) return;
  if (state.mode === 'exam' && state.examSubmitted) return;
  state.answers[qid] = state.answers[qid] === val ? null : val;
  saveState();
  render();
}}

function setBlank(qid, idx, val, total) {{
  const cur = Array.isArray(state.answers[qid]) ? [...state.answers[qid]] : Array(total).fill('');
  cur[idx] = val;
  state.answers[qid] = cur;
  saveState();
}}

function setSub(qid, val) {{
  state.answers[qid] = val;
  saveState();
}}

function checkOne(qid) {{
  const q = QUESTIONS.find(x => x.id === qid);
  state.checked[qid] = true;
  const res = gradeQ(q, state.answers[qid]);
  if (res === false) state.mistakes[qid] = true;
  saveState();
  render();
}}

function selfEval(qid, ok) {{
  state.selfEval[qid] = ok;
  if (!ok) state.mistakes[qid] = true;
  else delete state.mistakes[qid];
  saveState();
  render();
}}

function removeMistake(qid) {{
  delete state.mistakes[qid];
  saveState();
  render();
}}

function toggleDoubt(qid) {{
  if (state.doubts[qid]) delete state.doubts[qid]; else state.doubts[qid] = true;
  saveState();
  render();
}}

function submitExam() {{
  state.examSubmitted = true;
  QUESTIONS.forEach(q => {{
    state.checked[q.id] = true;
    const r = gradeQ(q, state.answers[q.id]);
    if (r === false) state.mistakes[q.id] = true;
  }});
  saveState();
  render();
}}

function resetAll() {{
  if (!confirm('确认清空全部本地作答与错题记录吗？')) return;
  state = defaultState();
  saveState();
  render();
}}

function formatAns(q) {{
  if (q.answer === null || q.answer === undefined || q.answer === '') return '（暂无标准答案）';
  if (q.type === 'judge') return q.answer ? '正确 (√)' : '错误 (×)';
  if (Array.isArray(q.answer)) {{
    if (q.type === 'blank') return q.answer.map((s,i) => '('+(i+1)+') ' + (Array.isArray(s) ? s.join(' / ') : s)).join('； ');
    return q.answer.join('');
  }}
  return String(q.answer);
}}

function render() {{
  document.getElementById('mode-practice').className = 'btn' + (state.mode === 'practice' ? ' active' : '');
  document.getElementById('mode-exam').className = 'btn' + (state.mode === 'exam' ? ' active' : '');
  document.getElementById('btn-submit-exam').style.display = (state.mode === 'exam' && !state.examSubmitted) ? 'inline-block' : 'none';

  // 来源筛选
  const groups = {{}};
  QUESTIONS.forEach(q => {{ groups[q.sourceGroup] = (groups[q.sourceGroup] || 0) + 1; }});
  let sfHtml = '<span style="font-size:12px;color:var(--muted)">题源：</span>';
  sfHtml += `<button class="pill ${{filterSource==='ALL'?'active':''}}" onclick="filterSource='ALL';render()">全部 (${{QUESTIONS.length}})</button>`;
  Object.keys(groups).forEach(g => {{
    sfHtml += `<button class="pill ${{filterSource===g?'active':''}}" onclick="filterSource=${{JSON.stringify(g)}};render()">${{esc(g)}} (${{groups[g]}})</button>`;
  }});
  document.getElementById('source-filters').innerHTML = sfHtml;

  const mistakeCnt = Object.keys(state.mistakes).length;
  const doubtCnt = Object.keys(state.doubts).length;
  document.getElementById('status-filters').innerHTML =
    '<span style="font-size:12px;color:var(--muted)">状态：</span>' +
    [['ALL','全部'],['UNANSWERED','未作答'],['MISTAKE','❌ 本次错题 ('+mistakeCnt+')'],['DOUBT','❓ 已标疑问 ('+doubtCnt+')']]
      .map(([k,lbl]) => `<button class="pill ${{filterStatus===k?'active':''}}" onclick="filterStatus='${{k}}';render()">${{lbl}}</button>`).join('');

  // 统计条
  let answered = 0, okCnt = 0, errCnt = 0;
  QUESTIONS.forEach(q => {{
    if (isAnswered(q)) answered++;
    const showRes = (state.mode === 'practice' && state.checked[q.id]) || (state.mode === 'exam' && state.examSubmitted);
    if (showRes) {{
      const r = q.type === 'subjective' ? (q.id in state.selfEval ? state.selfEval[q.id] : null) : gradeQ(q, state.answers[q.id]);
      if (r === true) okCnt++; else if (r === false) errCnt++;
    }}
  }});
  document.getElementById('stats-bar').innerHTML =
    `<span>已作答：<strong>${{answered}} / ${{QUESTIONS.length}}</strong></span>` +
    `<span style="color:var(--ok)">判对：<strong>${{okCnt}}</strong></span>` +
    `<span style="color:var(--danger)">判错：<strong>${{errCnt}}</strong></span>` +
    `<span style="color:var(--warn)">本次错题本：<strong>${{mistakeCnt}}</strong></span>`;

  const list = QUESTIONS.filter(q => {{
    if (filterSource !== 'ALL' && q.sourceGroup !== filterSource) return false;
    if (filterStatus === 'UNANSWERED' && isAnswered(q)) return false;
    if (filterStatus === 'MISTAKE' && !state.mistakes[q.id]) return false;
    if (filterStatus === 'DOUBT' && !state.doubts[q.id]) return false;
    return true;
  }});

  if (!list.length) {{
    document.getElementById('quiz-root').innerHTML = '<div class="q-card" style="text-align:center;color:var(--muted)">当前筛选条件下暂无题目</div>';
    return;
  }}

  document.getElementById('quiz-root').innerHTML = list.map((q, idx) => {{
    const ua = state.answers[q.id];
    const showRes = (state.mode === 'practice' && state.checked[q.id]) || (state.mode === 'exam' && state.examSubmitted);
    const res = showRes ? (q.type === 'subjective' ? (q.id in state.selfEval ? state.selfEval[q.id] : null) : gradeQ(q, ua)) : null;

    let bodyHtml = '';
    if (q.type === 'single' || q.type === 'multi') {{
      const expSet = Array.isArray(q.answer) ? q.answer.map(x=>String(x).toUpperCase()) : [String(q.answer || '').toUpperCase()];
      bodyHtml = (q.options || []).map((opt, oi) => {{
        const m = String(opt).match(/^([A-H])\\s*[.．、)）]\\s*(.*)$/);
        const letter = m ? m[1] : String.fromCharCode(65 + oi);
        const txt = m ? m[2] : opt;
        const sel = q.type === 'multi' ? (Array.isArray(ua) && ua.includes(letter)) : ua === letter;
        let cls = 'opt' + (sel ? ' selected' : '');
        if (showRes && q.answer) {{
          if (expSet.includes(letter)) cls += ' correct';
          else if (sel) cls += ' wrong';
        }}
        return `<button class="${{cls}}" onclick="selectOpt('${{q.id}}','${{letter}}',${{q.type==='multi'}})"><span class="opt-k">${{letter}}</span><span>${{esc(txt)}}</span></button>`;
      }}).join('');
    }} else if (q.type === 'judge') {{
      bodyHtml = [true, false].map(v => {{
        const sel = ua === v;
        let cls = 'opt' + (sel ? ' selected' : '');
        if (showRes && typeof q.answer === 'boolean') {{
          if (q.answer === v) cls += ' correct';
          else if (sel) cls += ' wrong';
        }}
        return `<button class="${{cls}}" style="max-width:220px;display:inline-flex;margin-right:10px" onclick="selectJudge('${{q.id}}',${{v}})"><span class="opt-k">${{v?'✓':'✕'}}</span><span>${{v?'正确':'错误'}}</span></button>`;
      }}).join('');
    }} else if (q.type === 'blank') {{
      const total = Array.isArray(q.answer) && q.answer.length ? q.answer.length : 1;
      const cur = Array.isArray(ua) ? ua : [];
      bodyHtml = Array.from({{length: total}}, (_, bi) =>
        `<input class="blank-inp" placeholder="第 ${{bi+1}} 空答案..." value="${{esc(cur[bi] || '')}}" onchange="setBlank('${{q.id}}',${{bi}},this.value,${{total}})" />`
      ).join('');
    }} else {{
      bodyHtml = `<textarea class="sub-inp" rows="4" placeholder="在此作答..." onchange="setSub('${{q.id}}',this.value)">${{esc(ua || '')}}</textarea>` +
        `<div class="print-lines"><div class="print-line"></div><div class="print-line"></div><div class="print-line"></div><div class="print-line"></div></div>`;
    }}

    const hintHtml = q.hint ? `<details class="no-print" style="margin-top:8px"><summary style="cursor:pointer;font-size:13px;color:var(--primary)">💡 思路点拨</summary><div class="hint-box">${{esc(q.hint)}}</div></details>` : '';
    const checkBtn = (state.mode === 'practice' && !showRes) ? `<div class="no-print" style="margin-top:10px"><button class="btn primary" onclick="checkOne('${{q.id}}')">✅ 核对本题</button></div>` : '';

    let ansHtml = '';
    if (showRes) {{
      const cls = res === true ? 'ok' : res === false ? 'err' : 'pending';
      const label = res === true ? '✓ 回答正确' : res === false ? '✕ 回答有误（已加入本次错题）' : '📝 请对照参考答案自评';
      const selfBtns = q.type === 'subjective'
        ? `<div class="no-print" style="margin-top:10px;display:flex;gap:8px"><button class="btn ok" onclick="selfEval('${{q.id}}',true)">✓ 我做对了</button><button class="btn danger" onclick="selfEval('${{q.id}}',false)">✕ 我做错了（加错题）</button></div>` : '';
      const clearMistakeBtn = state.mistakes[q.id] ? `<button class="btn no-print" style="margin-left:8px;font-size:12px" onclick="removeMistake('${{q.id}}')">移出本次错题</button>` : '';
      ansHtml = `<div class="ans-box ${{cls}}"><strong>${{label}}</strong>${{clearMistakeBtn}}<div style="margin-top:6px"><strong>参考答案：</strong>${{q.type==='subjective'?md(formatAns(q)):esc(formatAns(q))}}</div>${{q.explanation ? '<div style="margin-top:6px"><strong>解析：</strong>'+md(q.explanation)+'</div>' : ''}}${{selfBtns}}</div>`;
    }}

    return `<section class="q-card">
      <div class="q-head">
        <div class="row">
          <strong style="color:var(--primary)">${{q.id}}</strong>
          <span class="badge type">${{TYPE_NAME[q.type] || q.type}}</span>
          <span class="badge ${{q.sourceCategory==='variant'?'variant':''}}">${{esc(q.sourceBadge)}}</span>
        </div>
        <label class="no-print" style="font-size:12px;cursor:pointer;color:var(--muted)">
          <input type="checkbox" ${{state.doubts[q.id]?'checked':''}} onchange="toggleDoubt('${{q.id}}')" /> ❓ 标为疑问
        </label>
      </div>
      <div class="stem">${{md(q.stem)}}</div>
      ${{bodyHtml}}
      ${{hintHtml}}
      ${{checkBtn}}
      ${{ansHtml}}
    </section>`;
  }}).join('');
}}

function openExportModal() {{
  document.getElementById('export-modal').classList.add('open');
  buildExport('wrong');
}}
function closeExportModal() {{ document.getElementById('export-modal').classList.remove('open'); }}
function buildExport(scope) {{
  document.getElementById('exp-wrong').className = 'pill' + (scope==='wrong'?' active':'');
  document.getElementById('exp-all').className = 'pill' + (scope==='all'?' active':'');
  const picked = scope === 'wrong' ? QUESTIONS.filter(q => state.mistakes[q.id] || state.doubts[q.id]) : QUESTIONS;
  const lines = [
    `# 《${{COURSE_NAME}}》离线刷题答卷与错题复盘`,
    `- 导出时间：${{new Date().toLocaleString()}}`,
    `- 本次错题：${{Object.keys(state.mistakes).length}} 题｜标记疑问：${{Object.keys(state.doubts).length}} 题`,
    `> 请帮我深度分析以下错题与疑问：指出错因与易错陷阱，并给出简答题的改进建议。`,
    ''
  ];
  picked.forEach(q => {{
    const flags = [];
    if (state.mistakes[q.id]) flags.push('错题');
    if (state.doubts[q.id]) flags.push('❓疑问');
    lines.push(`### [${{q.id}}][${{q.sourceBadge}}][${{TYPE_NAME[q.type]||q.type}}]${{flags.length?'['+flags.join('/')+']':''}}`);
    lines.push(`**题目：** ${{q.stem}}`);
    lines.push(`**我的答案：** ${{state.answers[q.id] !== undefined && state.answers[q.id] !== null ? JSON.stringify(state.answers[q.id]) : '（未作答）'}}`);
    lines.push(`**参考答案：** ${{formatAns(q)}}`);
    lines.push('');
  }});
  document.getElementById('export-text').value = lines.join('\\n');
}}
function copyExport() {{
  navigator.clipboard?.writeText(document.getElementById('export-text').value);
  alert('已复制 Markdown 答卷文本！');
}}
function downloadExport() {{
  const blob = new Blob([document.getElementById('export-text').value], {{ type: 'text/markdown;charset=utf-8' }});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = `${{COURSE_NAME}}-错题复盘答卷.md`;
  a.click();
}}

render();
</script>
</body>
</html>
"""
