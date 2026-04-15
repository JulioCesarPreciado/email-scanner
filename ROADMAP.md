# Roadmap para Profesionalizar Email Scanner

Este documento define el camino para convertir el proyecto actual en una aplicación local/profesional para explorar, buscar, exportar y eliminar correos con asistencia de IA local.

El objetivo no es reescribir todo de golpe. La prioridad es mantener la app funcionando mientras se separan responsabilidades, se reduce el riesgo operativo y se prepara la base para crecer hacia un producto completo.

## Estado Actual

El proyecto ya cuenta con:

- Conexión IMAP.
- Caché local con SQLite.
- UI web local para listar correos.
- Vista individual de correo.
- Descarga de adjuntos individuales.
- Descarga de todos los adjuntos en ZIP.
- Exportación de correos.
- Selección múltiple y borrado desde UI.
- Agente IA local con Ollama.
- Filtro de candidatos para no mandar todos los correos al modelo.
- Búsqueda por remitente, asunto, carpeta y fecha.
- Ordenamiento por fecha.

La app ya es útil, pero todavía tiene estructura de prototipo: archivos grandes, responsabilidades mezcladas, poco aislamiento entre capas y falta de pruebas.

## Principios del Refactor

- Mantener la aplicación funcionando durante todo el proceso.
- Evitar reescrituras grandes sin necesidad.
- Priorizar seguridad en acciones destructivas.
- Separar lógica de negocio, UI, almacenamiento, IMAP e IA.
- Agregar pruebas donde hay riesgo real.
- Preparar una migración gradual hacia frameworks más robustos.

## Fase 1: Higiene del Proyecto

Objetivo: dejar el proyecto más presentable, reproducible y seguro para trabajar.

- [x] Crear `.env.example`.
- [x] Revisar `.gitignore`.
- [x] Excluir `cache.db`, `.env`, `__pycache__`, `.pyc`.
- [x] Crear `README.md`.
- [x] Documentar instalación de Ollama.
- [x] Documentar modelo recomendado para Mac M3 Pro 18 GB.
- [x] Documentar cómo arrancar la app.
- [x] Documentar advertencias de borrado real de correos.
- [x] Agregar sección de troubleshooting.

Archivos esperados:

```text
README.md
ROADMAP.md
.env.example
.gitignore
```

## Fase 2: Separar el Backend Actual

Objetivo: partir `ui/server.py` sin cambiar comportamiento.

Estructura propuesta:

```text
app/
  __init__.py
  config.py
  state.py
  server.py

  mail/
    __init__.py
    imap_client.py
    folders.py
    messages.py
    attachments.py
    deletion.py

  storage/
    __init__.py
    database.py
    repositories.py

  ai/
    __init__.py
    ollama_client.py
    prompts.py
    email_selector.py
    response_parser.py

  web/
    __init__.py
    handlers.py
    routes.py
```

Tareas:

- [ ] Mover carga de `.env` a `app/config.py`.
- [ ] Mover estado global a `app/state.py`.
- [ ] Mover funciones SQLite a `app/storage/database.py`.
- [ ] Mover lógica IMAP a `app/mail/`.
- [ ] Mover adjuntos y ZIP a `app/mail/attachments.py`.
- [ ] Mover borrado a `app/mail/deletion.py`.
- [ ] Mover Ollama a `app/ai/ollama_client.py`.
- [ ] Mover prompt y parsing a `app/ai/`.
- [ ] Dejar `app/server.py` como punto de entrada.
- [ ] Mantener compatibilidad temporal con `python3 ui/server.py` si conviene.

Resultado esperado: ningún archivo backend debería pasar de 250-300 líneas salvo casos justificados.

## Fase 3: Separar Frontend Sin Cambiar Framework

Objetivo: partir los HTML monolíticos en CSS y JS mantenibles.

Estructura propuesta:

```text
ui/
  index.html
  email.html
  static/
    css/
      base.css
      layout.css
      email-list.css
      chat.css
      email-detail.css
    js/
      api.js
      dates.js
      email-list.js
      selection.js
      export.js
      chat.js
      email-detail.js
      app.js
```

Tareas:

- [ ] Extraer estilos base a `base.css`.
- [ ] Extraer layout principal a `layout.css`.
- [ ] Extraer lógica de fechas a `dates.js`.
- [ ] Extraer llamadas HTTP a `api.js`.
- [ ] Extraer render de lista a `email-list.js`.
- [ ] Extraer selección múltiple a `selection.js`.
- [ ] Extraer exportación a `export.js`.
- [ ] Extraer chat IA a `chat.js`.
- [ ] Extraer detalle de correo a `email-detail.js`.
- [ ] Reducir `index.html` a estructura HTML mínima.
- [ ] Reducir `email.html` a estructura HTML mínima.

Resultado esperado: la UI sigue sin framework, pero ya es mantenible.

## Fase 4: Seguridad de Borrado

Objetivo: reducir riesgo de pérdida accidental de correos.

Problemas actuales:

- El borrado usa flags IMAP y `expunge`.
- En algunos servidores esto equivale a borrado fuerte.
- La acción puede afectar correos reales inmediatamente.

Mejoras:

- [ ] Implementar modo "Mover a papelera" como opción por defecto.
- [ ] Detectar carpeta Trash/Junk según servidor.
- [ ] Agregar configuración `DELETE_MODE=trash|expunge`.
- [ ] Mostrar confirmación con resumen antes de borrar.
- [ ] Incluir remitentes, carpetas y cantidad exacta.
- [ ] Agregar audit log local.
- [ ] Registrar acciones destructivas en SQLite.
- [ ] Permitir revisar historial de acciones.
- [ ] Considerar función de restaurar si se mueve a papelera.

Tabla sugerida:

```sql
CREATE TABLE actions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  action TEXT NOT NULL,
  created_at TEXT NOT NULL,
  payload_json TEXT NOT NULL
);
```

## Fase 5: Mejorar Base de Datos

Objetivo: que búsqueda, ordenamiento y filtros sean más confiables y rápidos.

Campos sugeridos para `emails`:

```sql
id INTEGER PRIMARY KEY AUTOINCREMENT,
uid TEXT NOT NULL,
folder TEXT NOT NULL,
from_addr TEXT DEFAULT '',
from_name TEXT DEFAULT '',
to_addr TEXT DEFAULT '',
subject TEXT DEFAULT '',
date_raw TEXT DEFAULT '',
date_ts INTEGER,
has_attachments INTEGER DEFAULT 0,
attachment_count INTEGER DEFAULT 0,
body_preview TEXT DEFAULT '',
created_at TEXT,
updated_at TEXT,
UNIQUE(uid, folder)
```

Índices sugeridos:

```sql
CREATE INDEX idx_emails_folder ON emails(folder);
CREATE INDEX idx_emails_date_ts ON emails(date_ts);
CREATE INDEX idx_emails_folder_date ON emails(folder, date_ts);
CREATE INDEX idx_emails_from ON emails(from_addr);
CREATE INDEX idx_emails_subject ON emails(subject);
```

Tareas:

- [ ] Crear sistema simple de migraciones.
- [ ] Agregar `date_ts`.
- [ ] Parsear fecha en backend.
- [ ] Ordenar por fecha desde DB.
- [ ] Guardar `has_attachments`.
- [ ] Guardar `attachment_count`.
- [ ] Guardar preview del cuerpo si es viable.
- [ ] Agregar búsqueda por índices.
- [ ] Evaluar SQLite FTS5 para búsqueda full-text.

## Fase 6: IA Local Más Robusta

Objetivo: hacer que la IA sea una capa confiable, no solo una llamada a Ollama.

Tareas:

- [ ] Definir esquema estricto de respuesta.
- [ ] Validar JSON con reglas propias.
- [ ] Reintentar si el modelo devuelve JSON inválido.
- [ ] Agregar fallback si Ollama no responde.
- [ ] Mostrar en UI cuando Ollama está cargando.
- [ ] Separar "intención" de "ejecución".
- [ ] No permitir que el modelo ejecute borrados directamente.
- [ ] Mantener confirmación humana obligatoria.
- [ ] Agregar tests para selección de candidatos.
- [ ] Agregar tests para parser de respuesta.

Flujo recomendado:

```text
Usuario -> clasificador/intención -> candidatos -> respuesta IA -> validación -> UI -> confirmación -> acción
```

## Fase 7: Pruebas

Objetivo: cubrir lo que puede romper datos o experiencia crítica.

Stack sugerido:

- `pytest`
- fixtures de correos falsos
- mocks de IMAP
- tests de funciones puras

Tests mínimos:

```text
tests/
  test_config.py
  test_date_parsing.py
  test_response_parser.py
  test_email_selector.py
  test_safe_filename.py
  test_attachments_zip.py
  test_delete_flow.py
```

Casos importantes:

- [ ] Parsear fechas raras de email.
- [ ] Buscar por año, mes, fecha completa.
- [ ] Exportar seleccionados vs visibles.
- [ ] ZIP con nombres duplicados.
- [ ] ZIP con nombres peligrosos.
- [ ] IA devuelve texto no JSON.
- [ ] IA intenta borrar sin confirmación.
- [ ] IMAP falla durante delete.
- [ ] Cache contiene correo que ya no existe.

## Fase 8: Logging y Observabilidad

Objetivo: poder entender qué pasó cuando algo falla.

Tareas:

- [ ] Reemplazar `print` por `logging`.
- [ ] Logs por módulo.
- [ ] Nivel configurable con `.env`.
- [ ] Log de sync.
- [ ] Log de llamadas Ollama.
- [ ] Log de errores IMAP.
- [ ] Log de acciones destructivas.
- [ ] Mostrar errores útiles en UI.

Ejemplo:

```python
logger.info("sync folder", extra={"folder": folder})
logger.warning("ollama timeout")
logger.error("delete failed", exc_info=True)
```

## Fase 9: Empaquetado Local

Objetivo: que el proyecto se pueda instalar y correr de forma consistente.

Tareas:

- [ ] Crear `pyproject.toml`.
- [ ] Definir comandos de desarrollo.
- [ ] Agregar script `email-scanner`.
- [ ] Agregar dependencias explícitas.
- [ ] Agregar `ruff` o `black`.
- [ ] Agregar `pytest`.
- [ ] Crear comando de inicialización de DB.

Ejemplo:

```bash
python -m app.server
pytest
ruff check .
```

## Fase 10: Frameworks Serios para Producto Completo

Esta fase sí sería una evolución de producto. No conviene hacerla antes de estabilizar lógica, seguridad y datos.

### Backend Recomendado

Opción recomendada: **FastAPI**

Ventajas:

- APIs tipadas.
- Documentación automática OpenAPI.
- Mejor manejo de endpoints.
- Pydantic para validar entradas/salidas.
- Fácil separar servicios.
- Buen soporte async si después se necesita.

Estructura futura:

```text
backend/
  app/
    main.py
    config.py
    dependencies.py
    routers/
      emails.py
      attachments.py
      ai.py
      sync.py
      actions.py
    services/
      imap_service.py
      email_service.py
      attachment_service.py
      ai_service.py
      sync_service.py
    repositories/
      email_repository.py
      action_repository.py
    models/
      email.py
      action.py
      ai.py
```

Endpoints futuros:

```text
GET    /emails
GET    /emails/{id}
DELETE /emails
GET    /emails/{id}/attachments/{index}
GET    /emails/{id}/attachments.zip
POST   /ai/chat
POST   /sync
GET    /sync/status
GET    /actions
```

### Frontend Recomendado

Opción recomendada: **React + Vite + TypeScript**

Ventajas:

- Componentes reutilizables.
- Estado más claro.
- Tipos para emails, adjuntos, acciones.
- Mejor escalabilidad de UI.
- Testing con Playwright/Vitest.

Estructura futura:

```text
frontend/
  src/
    api/
      client.ts
      emails.ts
      ai.ts
    components/
      EmailList.tsx
      EmailRow.tsx
      ChatPanel.tsx
      AttachmentList.tsx
      Toolbar.tsx
      ConfirmDialog.tsx
    pages/
      InboxPage.tsx
      EmailDetailPage.tsx
    hooks/
      useEmails.ts
      useSelection.ts
      useChat.ts
    utils/
      dates.ts
      export.ts
```

### Desktop App

Si quieres convertirlo en producto local instalable:

Opciones:

- **Tauri**: ligera, buena para apps locales.
- **Electron**: más pesada, ecosistema grande.

Recomendación: **Tauri**.

Ventajas:

- Menor consumo que Electron.
- Puede empaquetar UI web.
- Buena experiencia de app local.
- Ideal para herramienta personal/profesional de escritorio.

### Base de Datos Futura

Para app local:

- SQLite sigue siendo buena opción.
- Agregar migraciones.
- Usar SQLAlchemy o SQLModel si se usa FastAPI.
- Considerar FTS5 para búsqueda.

Para producto multiusuario:

- PostgreSQL.
- Workers para sync.
- Autenticación.
- Cifrado de credenciales.

## Fase 11: Seguridad de Credenciales

Objetivo: no manejar contraseñas IMAP de forma frágil.

Tareas:

- [ ] No guardar password plano en `.env` salvo desarrollo.
- [ ] Usar keychain de macOS.
- [ ] Soportar app passwords.
- [ ] Cifrar tokens/credenciales si se guardan.
- [ ] Evitar logs con datos sensibles.
- [ ] Agregar botón para cerrar sesión.
- [ ] Limpiar estado de password al cerrar.

Opciones:

- macOS Keychain.
- `keyring` en Python.
- OAuth si se soporta Gmail/Microsoft más adelante.

## Fase 12: Funciones de Producto

Ideas para una versión completa:

- [ ] Etiquetas locales.
- [ ] Reglas automáticas.
- [ ] Vista de correos con adjuntos.
- [ ] Vista de correos con posibles credenciales.
- [ ] Búsqueda avanzada.
- [ ] Filtros por dominio.
- [ ] Filtros por tamaño.
- [ ] Filtros por fecha relativa.
- [ ] Exportación de conversaciones.
- [ ] Reporte de limpieza.
- [ ] Dashboard de remitentes frecuentes.
- [ ] Modo revisión antes de borrar.
- [ ] Modo dry-run.
- [ ] Restaurar desde papelera.

## Orden Recomendado de Ejecución

1. Higiene del proyecto.
2. Separar backend actual.
3. Separar frontend actual.
4. Seguridad de borrado.
5. Mejorar base de datos.
6. Pruebas mínimas.
7. Logging.
8. Empaquetado local.
9. Migrar backend a FastAPI.
10. Migrar frontend a React/Vite/TypeScript.
11. Empaquetar con Tauri.

## Criterio de "Listo para Producto"

El proyecto se puede considerar producto local sólido cuando:

- [ ] Se instala con pasos claros.
- [ ] Tiene `.env.example`.
- [ ] Tiene README completo.
- [ ] El backend está separado por módulos.
- [ ] La UI no está en archivos monolíticos.
- [ ] El borrado tiene confirmación y audit log.
- [ ] Existe modo seguro de mover a papelera.
- [ ] Hay tests para lógica crítica.
- [ ] Hay logs útiles.
- [ ] Las credenciales no se manejan de forma insegura.
- [ ] La app se puede arrancar con un comando claro.

## Nota Final

El proyecto ya tiene valor real. El siguiente paso no debería ser agregar muchas funciones nuevas, sino consolidar la base: separar módulos, proteger acciones destructivas y documentar bien. Después de eso, migrar a FastAPI + React/Tauri tendría mucho más sentido y menos riesgo.
