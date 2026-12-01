// Small Markdown renderer for the entry documents: headings, paragraphs, lists (nested, task boxes), fenced code,
// block quotes, tables, rules, and inline code, emphasis, links and images. Input is escaped before any markup
// is added, so document text never becomes HTML. `link(url, isImage)` maps relative URLs (entry files).
function renderMarkdown(src, link) {
  const esc = s => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  const safe = url => /^(https?:|mailto:|#)/i.test(url) || !/^[a-z][a-z0-9+.-]*:/i.test(url);

  function inline(text) {
    const codes = [];
    let s = esc(text).replace(/`([^`]+)`/g, (_, c) => `\u0000${codes.push(`<code>${c}</code>`) - 1}\u0000`);
    s = s.replace(/!\[([^\]]*)\]\(([^)\s]+)[^)]*\)/g, (m, alt, url) =>
      safe(url) ? `<img alt="${alt}" src="${link(url, true)}">` : m);
    s = s.replace(/\[([^\]]+)\]\(([^)\s]+)[^)]*\)/g, (m, label, url) => {
      if (!safe(url)) return m;
      const target = link(url, false);
      const ext = /^https?:/i.test(url) ? ' target="_blank" rel="noopener"' : "";
      return `<a href="${target}"${ext}>${label}</a>`;
    });
    s = s.replace(/\*\*(.+?)\*\*|__(.+?)__/g, (_, a, b) => `<strong>${a || b}</strong>`);
    s = s.replace(/(^|[^\w*])\*(?!\s)(.+?)\*(?!\w)|(^|\W)_(?!\s)(.+?)_(?!\w)/g,
      (_, p1, a, p2, b) => `${p1 ?? p2}<em>${a ?? b}</em>`);
    return s.replace(/\u0000(\d+)\u0000/g, (_, i) => codes[i]);
  }

  const cells = line => line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map(c => c.trim());
  const isRule = line => /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(line);
  const marker = /^(\s*)([-*+]|\d+[.)])\s+(.*)$/;

  function list(lines) {
    let out = "";
    const stack = [];
    for (const line of lines) {
      const m = line.match(marker);
      if (!m) {
        out = out.replace(/<\/li>$/, ` ${inline(line.trim())}</li>`);
        continue;
      }
      const indent = m[1].length;
      const tag = /\d/.test(m[2]) ? "ol" : "ul";
      while (stack.length && indent < stack[stack.length - 1].indent) out += `</${stack.pop().tag}></li>`;
      if (!stack.length || indent > stack[stack.length - 1].indent) {
        if (stack.length) out = out.replace(/<\/li>$/, "");
        stack.push({ indent, tag });
        out += `<${tag}>`;
      }
      const box = m[3].match(/^\[([ xX])\]\s+(.*)$/);
      out += box
        ? `<li class="task"><input type="checkbox" disabled${box[1] === " " ? "" : " checked"}> ${inline(box[2])}</li>`
        : `<li>${inline(m[3])}</li>`;
    }
    while (stack.length) out += `</${stack.pop().tag}>` + (stack.length ? "</li>" : "");
    return out;
  }

  function blocks(lines) {
    let out = "";
    let para = [];
    const flush = () => {
      if (para.length) out += `<p>${para.map(inline).join(" ")}</p>`;
      para = [];
    };
    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];
      let m;
      if ((m = line.match(/^\s*(```|~~~)/))) {
        flush();
        const body = [];
        while (++i < lines.length && !lines[i].trim().startsWith(m[1])) body.push(lines[i]);
        out += `<pre><code>${esc(body.join("\n"))}</code></pre>`;
      } else if (!line.trim()) {
        flush();
      } else if ((m = line.match(/^(#{1,6})\s+(.*?)\s*#*\s*$/))) {
        flush();
        out += `<h${m[1].length}>${inline(m[2])}</h${m[1].length}>`;
      } else if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(line)) {
        flush();
        out += "<hr>";
      } else if (line.includes("|") && i + 1 < lines.length && isRule(lines[i + 1])) {
        flush();
        const head = cells(line);
        i++;
        let rows = "";
        while (i + 1 < lines.length && lines[i + 1].includes("|") && lines[i + 1].trim()) {
          rows += `<tr>${cells(lines[++i]).map(c => `<td>${inline(c)}</td>`).join("")}</tr>`;
        }
        out += `<div class="table"><table><thead><tr>${head.map(c => `<th>${inline(c)}</th>`).join("")}`
          + `</tr></thead><tbody>${rows}</tbody></table></div>`;
      } else if (/^\s*>/.test(line)) {
        flush();
        const quote = [];
        for (; i < lines.length && /^\s*>/.test(lines[i]); i++) quote.push(lines[i].replace(/^\s*>\s?/, ""));
        i--;
        out += `<blockquote>${blocks(quote)}</blockquote>`;
      } else if (marker.test(line)) {
        flush();
        const items = [line];
        while (i + 1 < lines.length) {
          const next = lines[i + 1];
          const after = lines[i + 2] || "";
          if (marker.test(next) || (/^\s+\S/.test(next) && next.trim())) items.push(lines[++i]);
          else if (!next.trim() && /^\s+([-*+]|\d+[.)])\s/.test(after)) i++;
          else break;
        }
        out += list(items);
      } else {
        para.push(line.trim());
      }
    }
    flush();
    return out;
  }

  return blocks(src.replace(/\r\n?/g, "\n").split("\n"));
}
