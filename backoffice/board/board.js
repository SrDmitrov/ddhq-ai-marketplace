// Live backlog board: one page, a tab per kind, an entry modal. Routes live in the hash, so the browser's back
// button works too: #<kind>, #<kind>/<title> (entry files), #<kind>/<title>/<file> (one file).
(() => {
  const $ = id => document.getElementById(id);
  const POLL_MS = 2000;
  const TAB_KEY = "backlog-tab";
  let data = null;
  let stamp = "";
  let entryKey = "";
  let files = [];
  let shownText = null; // raw text of the file shown in the modal, for Copy

  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  }

  const api = (path, params) => fetch(path + (params ? "?" + new URLSearchParams(params) : ""), { cache: "no-store" })
    .then(r => { if (!r.ok) throw new Error(r.status); return r; });

  // Routing
  function route() {
    const [kind, title, file] = location.hash.slice(1).split("/").map(decodeURIComponent);
    const kinds = Object.keys(data.kinds);
    let saved = null;
    try { saved = localStorage.getItem(TAB_KEY); } catch {}
    const k = kinds.includes(kind) ? kind : kinds.includes(saved) ? saved : kinds[0];
    return { kind: k, title: kind === k ? title || "" : "", file: file || "" };
  }
  const href = (...parts) => "#" + parts.map(encodeURIComponent).join("/");
  const go = (...parts) => { location.hash = href(...parts); };

  // Board
  function rankOf(k, x) {
    const i = k.ranks.indexOf(x[k.rankField]);
    return i < 0 ? k.ranks.length : i;
  }

  function pickedRanks(k) {
    const picked = [...$("rank").querySelectorAll("input:checked")].map(i => i.value);
    return picked.length < k.ranks.length ? picked : [];
  }

  function matches(k, x) {
    const q = $("search").value.trim().toLowerCase();
    const picked = pickedRanks(k);
    return (!picked.length || picked.includes(x[k.rankField]))
      && (!$("feedback").checked || x.awaiting_feedback === "yes")
      && (!$("techprio").checked || x.technical_priority === "yes")
      && data.platforms.every(p => !$("p-" + p).checked || x.platforms.split(" ").includes(p))
      && (!q || [x.jira_reference, x.branch, x[k.titleField]].some(v => (v || "").toLowerCase().includes(q)));
  }

  function card(kind, k, x) {
    const card = el("a", "card");
    card.href = href(kind, x[k.titleField]);
    const top = el("div", "top");
    const ref = el("div");
    ref.append(el("div", "jira", x.jira_reference), el("div", "created", x.report_date));
    top.append(ref);
    const flags = el("div", "flags");
    if (x.technical_priority === "yes") flags.append(el("span", "pill techprio", "Tech priority"));
    if (x.awaiting_feedback === "yes") flags.append(el("span", "pill feedback", "Needs feedback"));
    if (flags.childElementCount) top.append(flags);
    card.append(top, el("div", "title", x[k.titleField]));
    if (x.branch) card.append(el("div", "branch", x.branch.split(" ").join("\n")));
    if (x.pr_status) {
      const row = el("div", "chips");
      row.append(el("span", `pill pr ${x.pr_status}`, `PR ${x.pr_status}`));
      card.append(row);
    }
    const platforms = x.platforms.split(" ").filter(Boolean);
    if (platforms.length) {
      const row = el("div", "chips");
      row.append(...platforms.map(p => el("span", "pill platform", p)));
      card.append(row);
    }
    if (x[k.rankField]) {
      const row = el("div", "chips");
      row.append(el("span", `pill ${x[k.rankField]}`, x[k.rankField]));
      card.append(row);
    }
    card.append(el("div", "dates", `Last update ${x.last_update}`));
    return card;
  }

  function rankMenu(k) {
    const menu = $("rank").querySelector(".menu");
    if (menu.dataset.for === k.rankField) return;
    menu.dataset.for = k.rankField;
    menu.replaceChildren(...k.ranks.map(r => {
      const label = el("label");
      const box = el("input");
      box.type = "checkbox";
      box.value = r;
      box.checked = true;
      box.addEventListener("input", renderBoard);
      label.append(box, r);
      return label;
    }));
  }

  function renderTabs(kind) {
    $("tabs").replaceChildren(...Object.entries(data.kinds).map(([name, k]) => {
      const tab = el("a", "tab");
      tab.href = href(name);
      tab.dataset.kind = name;
      tab.setAttribute("aria-current", name === kind ? "page" : "false");
      tab.append(el("span", "", k.title), el("span", "n", k.rows.length));
      return tab;
    }));
  }

  function renderBoard() {
    const { kind } = route();
    const k = data.kinds[kind];
    document.body.dataset.kind = kind;
    rankMenu(k);
    renderTabs(kind);
    const picked = pickedRanks(k);
    $("rank").querySelector("summary").textContent = picked.length ? picked.join(", ") : `Any ${k.rankField}`;
    const known = new Set(k.columns.flatMap(c => c.statuses));
    const other = k.rows.some(x => !known.has(x.status)) ? [{ label: "other", statuses: null }] : [];
    const shown = k.rows.filter(x => matches(k, x));
    $("total").textContent = `${shown.length}/${k.rows.length}`;
    const board = $("board");
    const scroll = [...board.querySelectorAll(".cards")].map(c => c.scrollTop);
    board.replaceChildren();
    for (const column of [...k.columns, ...other]) {
      const inColumn = shown
        .filter(x => column.statuses ? column.statuses.includes(x.status) : !known.has(x.status))
        .sort((a, b) => (b.technical_priority === "yes") - (a.technical_priority === "yes") || rankOf(k, a) - rankOf(k, b) || b.last_update.localeCompare(a.last_update));
      const col = el("section", "column");
      const h = el("h2");
      h.append(el("span", "", column.label), el("span", "n", inColumn.length));
      const cards = el("div", "cards");
      cards.append(...inColumn.map(x => card(kind, k, x)));
      col.append(h, cards);
      board.append(col);
    }
    board.querySelectorAll(".cards").forEach((c, i) => { c.scrollTop = scroll[i] || 0; });
  }

  // Entry modal
  function fileUrl(kind, folder, path) {
    return "api/file?" + new URLSearchParams({ kind, folder, path });
  }

  // Relative links in a document point at other files of the same entry.
  function resolver(kind, title, folder, base) {
    return (url, isImage) => {
      if (/^(https?:|mailto:|#)/i.test(url)) return url;
      const parts = (base.includes("/") ? base.replace(/[^/]*$/, "") + url : url).split("/");
      const path = [];
      for (const p of parts) {
        if (p === "..") path.pop();
        else if (p && p !== ".") path.push(p);
      }
      const rel = decodeURIComponent(path.join("/").replace(/[?#].*$/, ""));
      return isImage ? fileUrl(kind, folder, rel) : href(kind, title, rel);
    };
  }

  async function showFile(kind, title, folder, file) {
    const body = $("m-body");
    const info = files.find(f => f.path === file);
    if (!info) {
      body.replaceChildren(el("p", "empty", `${file} is not in this entry.`));
      return;
    }
    const url = fileUrl(kind, folder, file);
    const download = $("download");
    download.href = url;
    download.download = file.split("/").pop();
    download.hidden = false;
    const view = el("article", "doc");
    if (info.type === "image") {
      const img = el("img");
      img.src = url;
      img.alt = file;
      view.append(img);
    } else if (info.type === "other") {
      const a = el("a", "", `Open ${file}`);
      a.href = url;
      a.target = "_blank";
      view.append(a);
    } else {
      const text = await (await api(url)).text();
      shownText = text;
      $("copy").hidden = false;
      if (info.type === "md") view.innerHTML = renderMarkdown(text, resolver(kind, title, folder, file));
      else view.append(el("pre", "", text));
    }
    const top = body.scrollTop;
    body.replaceChildren(el("div", "path", file), view);
    body.scrollTop = top;
  }

  function showList(kind, title) {
    const body = $("m-body");
    if (!files.length) {
      body.replaceChildren(el("p", "empty", "This entry has no files yet."));
      return;
    }
    const list = el("div", "files");
    list.append(...files.map(f => {
      const a = el("a", `file ${f.type}`);
      a.href = href(kind, title, f.path);
      a.append(el("span", "name", f.path), el("span", "type", f.type === "md" ? "document" : f.type));
      return a;
    }));
    body.replaceChildren(list);
  }

  async function renderModal(force) {
    const { kind, title, file } = route();
    const modal = $("modal");
    if (!title) {
      if (modal.open) modal.close();
      entryKey = "";
      return;
    }
    const k = data.kinds[kind];
    const row = k.rows.find(x => x[k.titleField] === title);
    $("m-ref").textContent = row ? row.jira_reference : "";
    $("m-title").textContent = title;
    $("m-status").textContent = row ? row.status : "not in backlog";
    $("back").hidden = !file;
    $("download").hidden = $("copy").hidden = true;
    shownText = null;
    if (!modal.open) modal.showModal();
    const folder = row ? row.folder : "";
    if (!folder) {
      files = [];
      $("m-body").replaceChildren(el("p", "empty", "No entry folder for this row."));
      return;
    }
    const key = kind + "/" + folder;
    if (force || key !== entryKey) {
      files = (await (await api("api/entry", { kind, folder })).json()).files;
      entryKey = key;
    }
    if (file) await showFile(kind, title, folder, file);
    else showList(kind, title);
  }

  // Data and live refresh
  async function load() {
    data = await (await api("api/board")).json();
    stamp = data.stamp;
    document.title = data.project ? `${data.project} backlog` : "Backlog";
    $("project").textContent = data.project;
    $("platforms").replaceChildren(...data.platforms.map(p => {
      const old = $("p-" + p);
      const label = el("label", "check");
      const box = el("input");
      box.type = "checkbox";
      box.id = "p-" + p;
      box.checked = old ? old.checked : false;
      box.addEventListener("input", renderBoard);
      label.append(box, p.charAt(0).toUpperCase() + p.slice(1));
      return label;
    }));
  }

  async function poll() {
    try {
      const now = (await (await api("api/stamp")).json()).stamp;
      $("offline").hidden = true;
      if (now !== stamp) {
        await load();
        renderBoard();
        await renderModal(true);
      }
    } catch {
      $("offline").hidden = false;
    }
    setTimeout(poll, POLL_MS);
  }

  async function start() {
    await load();
    for (const id of ["search", "feedback", "techprio"]) $(id).addEventListener("input", renderBoard);
    document.addEventListener("click", e => { if (!$("rank").contains(e.target)) $("rank").open = false; });
    const close = () => go(route().kind);
    $("close").addEventListener("click", close);
    $("back").addEventListener("click", () => { const r = route(); go(r.kind, r.title); });
    $("copy").addEventListener("click", async () => {
      const btn = $("copy");
      try {
        await navigator.clipboard.writeText(shownText);
        btn.title = "Copied";
        btn.classList.add("done");
      } catch {
        btn.title = "Copy failed";
      }
      setTimeout(() => { btn.title = "Copy"; btn.classList.remove("done"); }, 1500);
    });
    $("modal").addEventListener("cancel", e => { e.preventDefault(); close(); });
    $("modal").addEventListener("click", e => { if (e.target === $("modal")) close(); });
    window.addEventListener("hashchange", () => {
      const { kind } = route();
      try { localStorage.setItem(TAB_KEY, kind); } catch {}
      renderBoard();
      renderModal(false).catch(() => {});
    });
    renderBoard();
    await renderModal(false);
    setTimeout(poll, POLL_MS);
  }

  start().catch(() => { $("offline").hidden = false; setTimeout(() => location.reload(), POLL_MS); });
})();
