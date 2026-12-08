# Android PR template (default)

Used only when the project has no `docs/pr-template.md` and the user confirmed it. Bold and italic only, no headers. Paste it as the PR description and fill each field.

- `Ticket`: the tracker issue link.
- `Descripción`: the task, then the 3-4 line change summary (for a bug, its cause).
- `Desarrollo`: the development bullets.
- Checkboxes: `[✅]` for a point that applies and was done; `[ ]` otherwise.
- Under `Validación`: an italic line with the verification (unit tests, QA results).
- `Screenshots`: "no aplica, sin vistas nuevas" when there are no new views.

```markdown
**Ticket**:

**Descripción**:

**Desarrollo**:

[ ] He escrito tests.

**Validación**:

[ ] He probado en emulador.

[ ] He probado en dispositivo móvil.

[ ] He probado en Tablet.

*Si algún punto aplica añadir: ✅. Si algún punto del checklist no es aplicable, déjalo vacío.*

**Screenshots de la solución** *(si se añaden nuevas vistas)*:
```
