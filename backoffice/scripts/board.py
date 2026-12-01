"""Generate <root>/backlog.html: a self-contained board (CSS, scripts and rows inlined) for one kind."""
import html
import json
import os

from config import PLUGIN_ROOT

BOARD = os.path.join(PLUGIN_ROOT, "board")


def _read(name):
    with open(os.path.join(BOARD, name), encoding="utf-8") as fh:
        return fh.read()


def _script_safe(text):
    return text.replace("</", "<\\/")


def render(project, kind, rows):
    """HTML text of the board for `rows`."""
    k = project.kinds[kind]
    platforms = project.platforms()
    config = {"titleField": k["title_column"], "rankField": k["level"]["column"], "ranks": k["level"]["values"],
              "columns": k["board"]["columns"], "platforms": platforms, "rows": rows}
    filters = "\n".join('  <label class="check"><input id="%s" type="checkbox">%s</label>'
                        % (html.escape(p), html.escape(p.capitalize())) for p in platforms)
    page = _read("backlog.html")
    for key, value in (("@@CSS@@", _read("backlog.css")),
                       ("@@THEME_JS@@", _script_safe(_read("backlog-theme.js"))),
                       ("@@BOARD_JS@@", _script_safe(_read("backlog.js"))),
                       ("@@PLATFORM_FILTERS@@", filters),
                       ("@@TITLE@@", html.escape(k["board"]["title"])),
                       ("@@PROJECT@@", html.escape(project.cfg.get("project") or "")),
                       ("@@CONFIG@@", _script_safe(json.dumps(config, ensure_ascii=False)))):
        page = page.replace(key, value)
    return page


def write(project, kind, rows):
    import backlog
    backlog.write_atomic(os.path.join(project.root(kind), "backlog.html"), render(project, kind, rows))
