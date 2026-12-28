# Plan: {slug}

- **Tipo:** fix | refactor | rule
- **Aprobado:** YYYY-MM-DD
- **Plataforma:** {plataforma a la que va dirigido el plan}
- **Rama:** `{rama}` <!-- only once the branch exists; else delete the line -->
- **Documentos de la entrada:** [`description.md`](description.md), [`diagnosis.md`](diagnosis.md)

## 1. Contexto

<!-- Why this plan exists, in 3-8 lines: what is wrong, for whom, the root
cause in one line (detail in diagnosis.md), and the wanted outcome. State what
is explicitly NOT being asked. -->

## 2. Mitigación inmediata

<!-- OPTIONAL. What is done in production before the fix ships (workaround,
manual data fix, config change), who runs it, and its current state. -->

## 3. Alcance

### 3.1 Ficheros afectados

<!-- Everything the change creates, modifies, or deletes, plus the callers and
consumers it touches, with line numbers as the plan gives them. Include the
closest existing precedent to mirror, and why it fits, when the plan names
one. -->

| Fichero | Acción | Qué cambia |
|---|---|---|
| `ruta/al/fichero` | crear / modificar / borrar | ... |

Precedente a seguir: `ruta/a/fichero/similar` ({por qué encaja})

### 3.2 Elementos opcionales

<!-- Include a line ONLY if the plan covers the element, with the reason it
is in scope. Omit the rest silently. Typical candidates:
  - Data: schema or data migration, backfill, seed defaults, retention
  - Access: authorization, roles, permissions, audit trail
  - Errors and text: new error codes, user-facing copy, translations
  - Identifiers: public vs internal ids exposed
  - Concurrency: locks, uniqueness, idempotency, ordering
  - Configuration: new settings, flags, per-environment values
  - Docs: docstrings, README, knowledge base, related plans made stale
  - Tests: new coverage, guards that must stay green -->

- **{Elemento}:** {qué implica}. {Por qué hace falta aquí.}

## 4. Decisiones

<!-- Decisions made during planning, each with its owner. `usuario` = the user
decided or chose it in the session. `agente` = the main session proposed it
and the user approved it only through the plan approval. Date from the
transcript. -->

| # | Decisión | Por qué | Responsable | Fecha |
|---|---|---|---|---|
| 1 | ... | ... | usuario / agente | YYYY-MM-DD |

## 5. Fases

<!-- The implementation plan, step by step, in the plan's order. Per phase:
the goal, its steps, and the nuances an implementer would otherwise miss
(ordering constraints, gotchas, things to leave untouched). Keep every file,
symbol, signature, and behavior the plan names. Tests are steps. -->

### Fase 1: {nombre}

**Objetivo:** {qué es cierto al terminar la fase}

1. {Paso: fichero, símbolo, comportamiento}
2. {Paso}
3. {Tests: qué comprueba cada uno}

**Matices:**
- {Orden, trampa o algo que no se toca}

### Fase 2: {nombre}

**Objetivo:** ...

1. ...

## 6. Verificación

<!-- The tests and checks the plan defines to prove the fix, each tied to the
decision or phase it supports: what is run, who runs it, where (environment),
and the expected result. -->

| # | Comprobación | Respalda | Quién / dónde | Resultado esperado |
|---|---|---|---|---|
| 1 | ... | decisión 1 / fase 2 | usuario, local | ... |

### QA

<!-- The plan's QA section: the type (completa: skill qa-backend o qa-frontend,
según `home_platform`, con informe; ligera: comprobaciones en la sesión
registradas en qa/results.json; ninguna, con el motivo), when QA starts, and
the cases. Keep every case. -->

- **Tipo:** completa | ligera | ninguna ({motivo})
- **Empieza:** {cuándo, p. ej. tras el último commit de implementación, antes de la PR}

| # | Flujo | Plataforma | Resultado esperado | Quién |
|---|---|---|---|---|
| 1 | ... | ... | ... | agente / usuario / `frontend:<plataforma>` |

## 7. Despliegue

<!-- OPTIONAL. Only when the plan defines a rollout: environment order, merge
targets, manual steps, who runs each one. -->

1. {Entorno o paso}: {qué se hace y quién}

## 8. Contrato

<!-- OPTIONAL. Only when something outside this change depends on its shape:
an API, a schema, a message format, a CLI, a config key, a UI-visible
behavior. Document each change as From -> To. Kind `solicitado` (the change
was asked for) or `colateral` (a side effect consumers must know about).
Name who is affected and what they must do. -->

| Superficie | Antes | Después | Tipo | Afecta a / acción necesaria |
|---|---|---|---|---|
| `GET /recurso` | devuelve `a` | devuelve `a`, `b` | solicitado | nadie, aditivo |
| config `x` | valor por defecto | eliminado | colateral | operaciones debe definir `y` |

## 9. Riesgos

### 9.1 Internos (del propio cambio)

<!-- What can go wrong while building or in the code: races, data already in
the system, edge cases, partial failure, a hard-to-reverse step. Each with its
mitigation or the reason it is accepted. -->

- **{Riesgo}.** {Impacto.} Mitigación: {…} / Aceptado porque: {…}

### 9.2 Externos (de desplegarlo)

<!-- What can go wrong once released: consumers, other environments, rollout
order between components, behavior until a manual step is done, rollback
limits, anything a reviewer should look at twice. -->

- **{Riesgo}.** {Impacto.} Mitigación: {…} / Aceptado porque: {…}

## 10. Fuera de alcance

<!-- What a reader might assume is included but is not, and why. -->

- {Elemento}: {por qué se excluye}

## 11. Preguntas abiertas

<!-- OPTIONAL. Ambiguities and questions the approved plan leaves open, as the
plan or the session states them: the options, any recommendation, and who
must answer. Recorded, never resolved. -->

1. **¿{Pregunta}?** Opciones: A ... / B ... Recomendación: {…} Responde: {usuario / persona}
