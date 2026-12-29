/**
 * 轻量级、防 XSS 的 Markdown 渲染器（专门适配题目里的表格、代码块和解析）。
 *
 * 知识点：防 XSS（跨站脚本攻击）
 * - 使用 v-html 时必须先对用户输入做 HTML 实体转义（< > & " '），
 *   再把安全的 Markdown 语法（表格、加粗、行内代码）转成对应 HTML 标签。
 */
function escapeHtml(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

function renderInline(escapedLine) {
  return escapedLine
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
}

function isTableDivider(line) {
  return /^\|(?:\s*:?-{3,}:?\s*\|)+$/.test(line.trim())
}

function splitTableRow(line) {
  return line
    .trim()
    .replace(/^\|/, '')
    .replace(/\|$/, '')
    .split('|')
    .map((c) => renderInline(escapeHtml(c.trim())))
}

export function renderMarkdown(rawText) {
  if (!rawText) return ''
  const lines = String(rawText).replace(/\r\n/g, '\n').split('\n')
  const out = []
  let i = 0

  while (i < lines.length) {
    const line = lines[i]

    // 1. 识别 Markdown 表格（表头行 + 分隔行）
    if (line.trim().startsWith('|') && i + 1 < lines.length && isTableDivider(lines[i + 1])) {
      const headers = splitTableRow(line)
      i += 2
      const bodyRows = []
      while (i < lines.length && lines[i].trim().startsWith('|')) {
        bodyRows.push(splitTableRow(lines[i]))
        i++
      }
      const thead = `<thead><tr>${headers.map((h) => `<th>${h}</th>`).join('')}</tr></thead>`
      const tbody = `<tbody>${bodyRows
        .map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join('')}</tr>`)
        .join('')}</tbody>`
      out.push(`<div class="md-table-wrap"><table class="md-table">${thead}${tbody}</table></div>`)
      continue
    }

    // 2. 识别缩进代码或同步伪代码段落
    if (/^\s{2,}\S/.test(line) || /^(semaphore |Process |while\()/.test(line.trim())) {
      const codeLines = []
      while (
        i < lines.length &&
        (/^\s{2,}\S/.test(lines[i]) ||
          /^(semaphore |Process |while\(|\})/.test(lines[i].trim()) ||
          (codeLines.length > 0 && lines[i].trim() === ''))
      ) {
        codeLines.push(escapeHtml(lines[i]))
        i++
      }
      out.push(`<pre class="md-code"><code>${codeLines.join('\n')}</code></pre>`)
      continue
    }

    // 3. Markdown 标题 / 引用 / 列表 / 普通段落
    const trimmed = line.trim()
    if (trimmed === '') {
      out.push('<div class="md-gap"></div>')
    } else if (/^#{1,4}\s+/.test(trimmed)) {
      const level = Math.min(4, trimmed.match(/^(#+)/)[1].length)
      const content = trimmed.replace(/^#+\s+/, '')
      out.push(`<h${level + 1} class="md-h md-h${level}">${renderInline(escapeHtml(content))}</h${level + 1}>`)
    } else if (trimmed.startsWith('> ')) {
      out.push(`<blockquote class="md-quote">${renderInline(escapeHtml(trimmed.slice(2)))}</blockquote>`)
    } else if (/^[-*+]\s+/.test(trimmed)) {
      out.push(`<div class="md-li">• ${renderInline(escapeHtml(trimmed.replace(/^[-*+]\s+/, '')))}</div>`)
    } else {
      out.push(`<p class="md-p">${renderInline(escapeHtml(line))}</p>`)
    }
    i++
  }

  return out.join('')
}
