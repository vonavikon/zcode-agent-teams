# agent-teams: equipos de agentes para ZCode

[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE) [![VirusTotal: v2.1.0a6 tarball, 0 of 62 flagged](https://img.shields.io/badge/VirusTotal-v2.1.0a6_tarball%3A_0_of_62_flagged-brightgreen)](https://www.virustotal.com/gui/file/bb38aa9e682db4511ca98d058d6d2c8f252c8eb170fd3f61f8dfcf0fd5265a1b)

[English](README.md) · [Русский](README.ru.md) · [中文](README.zh.md) · **Español** · [Français](README.fr.md)

Entregue una tarea a un equipo de especialistas de IA y manténgala bajo control sin leer código: describa lo que quiere en palabras claras, confirme el plan, mire el tablero y obtenga un resultado que se comprobó antes de ser aceptado, con un informe que puede mostrar a un responsable.

Una adaptación del enfoque de [Claude Code Agent Teams](https://code.claude.com/docs/en/agent-teams) a la mecánica de ZCode en la que el ciclo de aceptación lo impone el motor y no la disciplina de los agentes: varios agentes trabajan en worktrees de git aislados sobre una base de código común y cada resultado pasa la puerta de aceptación antes de integrarse.

## Qué hace por usted

| Su situación | Qué hace el motor |
|---|---|
| Tiene una tarea y ningún plan | Hace la única pregunta que importa ahora, muestra el plan en palabras, y el líder crea el equipo solo después de su sí |
| El trabajo está en marcha | Cada especialista trabaja en su propio espacio aislado y escribe solo en los archivos que se le dieron. Una escritura fuera de ellos hace fallar la comprobación |
| Un especialista entrega trabajo | Lo comprueba otra parte: el motor ejecuta los comandos de los criterios y solo el lead da el veredicto. Lo que pasó entra en el resultado byte por byte |
| Abre el tablero | Ve qué hace el equipo ahora, cuánto está hecho, en qué trabaja cada especialista, qué espera su decisión y cuánto presupuesto se ha gastado. En palabras claras, en inglés o en ruso, con un segundo nivel para los detalles técnicos |
| Tiene que intervenir | Desde el tablero: pausa, un intento más de una etapa, cancelar una etapa, detener el equipo (lo aceptado se ensambla igualmente), subir el presupuesto. Una acción con consecuencias pide confirmación primero |
| Un especialista deja de responder | No se pierde trabajo: la etapa vuelve a la cola (dentro del límite de reinicios), la carpeta del intento fallido se conserva y el tablero lo muestra |
| El dinero se agota | El motor sostiene el presupuesto del equipo y el límite por etapa. Cuando se agota, no empieza trabajo nuevo y el tablero dice por qué |
| El trabajo terminó | Un informe en un solo archivo, doce secciones, apto para mostrar a un responsable |

## Por qué es útil

- **Como herramienta.** Para trabajo que se divide en partes independientes: un mismo objeto revisado desde varias lentes (seguridad, rendimiento, cobertura), hipótesis concurrentes sobre un mismo bug, implementación por capas. Su atención va a las decisiones, no al proceso.
- **Como red de seguridad.** El tablero muestra solo lo que el motor registró. Un coste que no se conoce se dice que no se conoce.
- **Como base para construir.** Un porte del enfoque Claude Code Agent Teams a ZCode. Licencia MIT, sin red y sin dependencias: basta con Python 3.10 y git.

## Qué está demostrado y qué no

Demostrado con ejecuciones:

- Dos ejecuciones reales con agentes de modelo están registradas en el repositorio. El 25 de noviembre de 2026 dos ejecutores y dos verificadores independientes llevaron un cambio del propio motor por la aceptación y la integración. El 7 de diciembre de 2026 un equipo de cuatro etapas corrió sobre el motor publicado: un verificador detectó un defecto real, el líder entregó el trabajo de un especialista perdido y el equipo se detuvo desde el tablero con un ejecutor vivo. Lo que la segunda ejecución mostró mal está corregido desde 2.1.0a7, cada hallazgo sujeto por una prueba.
- 1568 pruebas automatizadas en macOS, con Python 3.10 a 3.15.
- El tablero de cien etapas y veinte especialistas se abre en un navegador en cerca de medio segundo.

Aún no demostrado:

- Que el tablero sea claro para personas sin formación técnica: no se ha hecho la sesión con cinco personas. La línea 2.1 se publica como versiones alfa, y 2.1.0 espera esa sesión.
- Si dos, tres o cinco ejecutores compensan frente a uno: la comparación no se ha ejecutado.
- Windows y Linux: los últimos cambios se ejecutaron solo en macOS.
- Una moneda distinta del dólar estadounidense.
- Un teléfono en la mano y un lector de pantalla.

## Qué incluye

- **Máquina de estados y estado en SQLite**: cada cambio de estado de una tarea es una transición protegida con cadena de hash en `state.db`; sin actualizaciones perdidas, auditoría completa, copias y migraciones automáticas
- **Espacios de trabajo aislados**: un worktree y una rama de git por intento de tarea, con el commit base registrado; el trabajo sin confirmar sobrevive a caídas y releases
- **Control de escrituras**: el diff real se compara con el `files_write` de la tarea; cualquier escritura fuera del conjunto tumba la puerta
- **Ejecución inmutable**: el submit exige un worktree limpio, fija una instantánea inmutable (git ref + SQLite) y la verificación se hace sobre esa instantánea; lo aprobado es byte a byte lo integrado
- **Puerta de aceptación mecánica**: el motor ejecuta los criterios con comando; un criterio obligatorio fallido anula un PASS. Un PASS exige además un informe de verificación estructurado (o un override del lead auditado). El ejecutor nunca verifica su propio trabajo: los veredictos exigen el token del lead, los envíos el token de ejecución
- **Puerta de integración y apply**: los SHA aceptados se fusionan en orden DAG en una rama de integración con comprobación opcional; apply es un paso aparte de fast-forward que rechaza un proyecto sucio o una base movida
- **Recuperación y fencing**: timeouts de lease, heartbeat y del intento completo; los intentos perdidos se aislan (token muerto, worktree en cuarentena conservado) y vuelven a la cola dentro de los límites
- **Observabilidad**: tokens desde las notificaciones de los subagentes, coste con indicadores de calidad explícitos, métricas de la ejecución incluida la comparación equipo frente a un solo agente, un informe HTML autosuficiente y una exportación idempotente a Langfuse
- **Tablero en vivo para un responsable no técnico**: `team.py ui` sirve una página de solo lectura e imprime su dirección (`--open` abre también el navegador): el plan como esquema, cómo fue el tiempo, qué hace ahora cada especialista, qué espera la decisión del responsable y por qué, hasta qué punto se puede confiar en los resultados, el gasto frente al presupuesto, los problemas y cómo terminó cada uno, y los archivos de cada resultado tal como se aceptaron, en palabras claras; por sí sola no cambia nada y deja actuar al responsable solo cuando el líder la inició con esa autoridad (punto siguiente). Se abre en inglés; un campo del encabezado la cambia al ruso, y las palabras del servidor siguen la elección
- **Un presupuesto que se respeta**: acuerde un presupuesto para el equipo y un límite por tarea; cuando se agota, no empieza trabajo nuevo (código de salida 2, `BUDGET_LIMIT`), los ejecutores en marcha no se detienen y el tablero dice por qué
- **Una tarea en palabras corrientes**: describa lo que quiere; el motor hace la única pregunta que importa ahora, muestra el plan en palabras claras y crea el equipo solo después de su sí (`team.py plan --brief`, `init --brief`)
- **El responsable puede actuar desde el tablero**: cuando el líder le presta autoridad, pausar y reanudar, permitir otro intento de una etapa, cancelar una etapa, detener todo el equipo, pedir una revisión, integrar, aplicar, subir el presupuesto, con confirmación donde hay consecuencias; el token del líder nunca llega a la página
- **Un informe para un responsable**: un solo archivo en palabras claras, doce secciones, apto para mostrar; los detalles técnicos quedan plegados al final


Roles: el lead es la sesión principal de ZCode; los teammates y verificadores son subagentes (los perfiles de rol están en `agents/`).

## Instalación

Clone el repositorio (`git clone https://github.com/vonavikon/zcode-agent-teams.git`). En ZCode: Plugin Marketplace → Add → Add Plugin Marketplace → indica el directorio del clon (marketplace.json está en su raíz). Después Personal → zcode-agent-teams → agent-teams → Install.

La skill aparece como `agent-teams`. El motor necesita Python 3.10+ y git, y nada más (solo la biblioteca estándar). El tablero no tiene inicio de sesión y, por defecto, responde solo en la máquina donde se inició. La exportación a Langfuse requiere además `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` y opcionalmente `LANGFUSE_HOST` (self-hosted funciona; las trazas van al endpoint OTLP, el modo events_only basta).

## Cómo funciona

```
lead: tasks.json (validated: DAG, paths, write overlaps)
  └─ team.py init                     prints the LEAD TOKEN once
  └─ spawn teammates (Agent tool, background)      ← 2-5 agents
       └─ teammate: claim (execution token, worktree) → work → submit
            └─ lead spawns a verifier (read-only) on each VERIFICATION REQUEST
                 ├─ engine runs command-backed criteria itself
                 ├─ PASS → verify --verdict pass --report report.json --lead-token ...
                 └─ FAIL → verify --verdict fail --feedback "..." --lead-token ... → executor fixes
                      (2nd FAIL by default → blocked: the lead releases it or handles it)
  └─ team.py integrate --lead-token ... [--check CMD] [--apply]
  └─ team.py status → all completed; report --out run.html; metrics; langfuse
  └─ team.py ui → the address of the live read-only board for the owner

```

## Recetas

- **Revisión con N lentes**: seguridad, rendimiento y cobertura sobre un mismo objeto; cada lente escribe su propio archivo
- **Hipótesis en competencia**: N investigadores independientes del mismo bug; el debate es una tarea aparte. Evita anclarse en la primera hipótesis
- **Implementación en paralelo por capas**: división en archivos disjuntos, `deps` fija el orden de las oleadas y la puerta de integración fusiona el resultado

## Cuándo no hace falta un equipo

Tareas secuenciales, ediciones de un solo archivo, muchas dependencias: una sesión o un subagente sale más barato. Los tokens crecen linealmente con cada teammate. `metrics` da una estimación de la ganancia: la suma de las duraciones de las tareas dividida por el tiempo total, no una ejecución con un solo agente.

## Estructura

```
plugins/agent-teams/
  .zcode-plugin/plugin.json          manifest (skills + agents)
  agents/                            executor and verifier role profiles
  skills/agent-teams/SKILL.md        the lead playbook
  skills/agent-teams/references/     teammate and verifier prompts
  skills/agent-teams/scripts/
    team.py                          engine CLI
    team_v02.py                      legacy v0.2 engine for old teams
    agent_teams/                     the package (engine, storage, locks,
                                     validation, workspaces, quality,
                                     observability, report, langfuse)
                                     + dashboard/ (the board page)
DESIGN.md                           el sistema visual del tablero: tokens, componentes, reglas
PRODUCT.md                          what the product is for and what is proven
SPEC.md                             the contract of the engine
BACKLOG.md                          what is done and what is open
docs/                                architecture, state machine, security,
                                     workspace isolation, verification,
                                     observability, cost model, testing,
                                     troubleshooting, i18n,
                                     usability protocol
schemas/tasks.schema.json            JSON Schema for the task spec
schemas/verification-report.schema.json  JSON Schema for a verification report
tests/                               unit, security, concurrency (real
                                     processes), integration scenarios
marketplace.json                     installation catalog
examples/                            task examples and run artifacts

```

## Compatibilidad

Los equipos creados por el motor v0.2 (archivos JSON sin `state.db`) siguen funcionando con `team_v02.py` (el motor heredado no está cubierto por las pruebas). Los equipos nuevos usan `team.py` y el motor SQLite. Los espejos v0.2 (`tasks.json`, `inbox/`, `events.jsonl`) se siguen escribiendo en cada mutación.

## Licencia

MIT
