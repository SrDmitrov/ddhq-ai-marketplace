// Board for a generated backlog.html (bm.py writes it with the rows embedded, so it works over file://).
// The page calls backlogBoard() with what differs per kind: title field, rank field and values, columns, platforms.
function backlogBoard({ titleField, rankField, ranks, columns, platforms, rows }) {
  const $ = id => document.getElementById(id);
  const rank = x => {
    const i = ranks.indexOf(x[rankField]);
    return i < 0 ? ranks.length : i;
  };
  const platformIds = platforms;
  const known = new Set(columns.flatMap(c => c.statuses));
  const other = rows.some(x => !known.has(x.status)) ? [{ label: "other", statuses: null }] : [];
  const items = rows;

  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  }

  // All or none ticked means no rank filter (so items without a rank stay visible too).
  const pickedRanks = () => {
    const picked = [...$("rank").querySelectorAll("input:checked")].map(i => i.value);
    return picked.length < ranks.length ? picked : [];
  };

  function matches(x) {
    const q = $("search").value.trim().toLowerCase();
    const picked = pickedRanks();
    return (!picked.length || picked.includes(x[rankField]))
      && (!$("feedback").checked || x.awaiting_feedback === "yes")
      && platformIds.every(p => !$(p).checked || x.platforms.split(" ").includes(p))
      && (!q || [x.jira_reference, x.branch, x[titleField]].some(v => v.toLowerCase().includes(q)));
  }

  function card(x) {
    const card = el("div", "card");
    const top = el("div", "top");
    const ref = el("div");
    ref.append(el("div", "jira", x.jira_reference), el("div", "created", x.report_date));
    top.append(ref);
    if (x.awaiting_feedback === "yes") top.append(el("span", "pill feedback", "Needs feedback"));
    card.append(top, el("div", "title", x[titleField]));
    if (x.branch) card.append(el("div", "branch", x.branch.split(" ").join("\n")));
    const platforms = x.platforms.split(" ").filter(Boolean);
    if (platforms.length) {
      const row = el("div", "chips");
      row.append(...platforms.map(p => el("span", "pill platform", p)));
      card.append(row);
    }
    if (x[rankField]) {
      const row = el("div", "chips");
      row.append(el("span", `pill ${x[rankField]}`, x[rankField]));
      card.append(row);
    }
    card.append(el("div", "dates", `Last update ${x.last_update}`));
    return card;
  }

  function render() {
    const picked = pickedRanks();
    $("rank").querySelector("summary").textContent = picked.length ? picked.join(", ") : `Any ${rankField}`;
    const shown = items.filter(matches);
    $("total").textContent = `${shown.length}/${items.length}`;
    const board = $("board");
    board.replaceChildren();
    for (const column of [...columns, ...other]) {
      const inColumn = shown
        .filter(x => column.statuses ? column.statuses.includes(x.status) : !known.has(x.status))
        .sort((a, b) => rank(a) - rank(b) || b.last_update.localeCompare(a.last_update));
      const col = el("section", "column");
      const h = el("h2");
      h.append(el("span", "", column.label), el("span", "", inColumn.length));
      const cards = el("div", "cards");
      cards.append(...inColumn.map(card));
      col.append(h, cards);
      board.append(col);
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    $("rank").querySelector(".menu").append(...ranks.map(r => {
      const label = el("label");
      const box = el("input");
      box.type = "checkbox";
      box.value = r;
      box.checked = true;
      label.append(box, r);
      return label;
    }));
    document.addEventListener("click", e => { if (!$("rank").contains(e.target)) $("rank").open = false; });
    for (const id of ["search", "rank", "feedback", ...platformIds]) $(id).addEventListener("input", render);
    render();
  });
}
