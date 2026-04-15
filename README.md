# Email Scanner

Aplicación local para explorar, buscar, exportar y eliminar correos por IMAP con apoyo de IA local usando Ollama.

La app corre en tu Mac, usa una caché local en SQLite y sirve una UI web en `http://localhost:8765`.

## Estado Actual

- Lista correos desde IMAP y los guarda en `cache.db`.
- Busca por remitente, asunto, carpeta y fecha.
- Ordena por fecha.
- Permite selección múltiple.
- Exporta correos filtrados o seleccionados.
- Muestra detalle de un correo.
- Descarga adjuntos individuales.
- Descarga todos los adjuntos de un correo en ZIP.
- Usa Ollama para consultar correos con lenguaje natural.
- Permite borrar correos seleccionados.

## Advertencia Sobre Borrado

El borrado actual marca correos con `\Deleted` en IMAP y ejecuta `expunge`.

En muchos servidores esto equivale a borrado real. Antes de usar la función de borrar:

- Revisa bien la selección.
- Prueba primero con pocos correos.
- Considera respaldar correos importantes.
- Evita usar comandos ambiguos con la IA para acciones destructivas.

Una fase futura del roadmap cambiará el comportamiento por defecto a "mover a papelera" y agregará auditoría local.

## Requisitos

- macOS.
- Python 3.10 o superior.
- Cuenta de correo con IMAP habilitado.
- Ollama instalado para usar IA local.
- Un modelo local descargado.

No hay dependencias Python externas por ahora; el backend usa librerías estándar de Python.

## Instalación

1. Instala Ollama:

```bash
brew install ollama
```

También puedes instalarlo desde `https://ollama.com/download`.

2. Descarga el modelo recomendado:

```bash
ollama pull gpt-oss:20b
```

Para una Mac M3 Pro con 18 GB de memoria unificada, `gpt-oss:20b` es el punto recomendado actual para mejor calidad local. Si quieres más velocidad y menor consumo, usa:

```bash
ollama pull qwen2.5:7b
```

o:

```bash
ollama pull llama3.1:8b
```

3. Crea tu archivo `.env`:

```bash
cp .env.example .env
```

4. Edita `.env` con tus datos IMAP:

```env
IMAP_HOST=imap.example.com
IMAP_PORT=993
EMAIL_USER=tu-correo@example.com
EMAIL_PASSWORD=
OLLAMA_URL=http://localhost:11434
OLLAMA_MODEL=gpt-oss:20b
OLLAMA_NUM_CTX=8192
OLLAMA_EMAIL_LIMIT=120
```

Si dejas `EMAIL_PASSWORD` vacío, la UI pedirá contraseña al conectar.

## Arrancar Ollama

Si Ollama no está corriendo como app o servicio:

```bash
ollama serve
```

Verifica que el modelo esté disponible:

```bash
ollama list
```

## Arrancar la App

Desde la raíz del proyecto:

```bash
python3 -m app.server
```

Por compatibilidad temporal, todavía funciona:

```bash
python3 ui/server.py
```

Abre:

```text
http://localhost:8765
```

Para detener la app, usa `Ctrl+C` en la terminal donde está corriendo.

Si necesitas encontrar el proceso del servidor:

```bash
lsof -nP -iTCP:8765 -sTCP:LISTEN
```

Después puedes detenerlo con:

```bash
kill -INT <PID>
```

Ollama es independiente de la app. Puedes detener la app y dejar Ollama corriendo.

## Configuración

| Variable | Requerida | Descripción |
| --- | --- | --- |
| `IMAP_HOST` | Sí | Host IMAP del proveedor de correo. |
| `IMAP_PORT` | No | Puerto IMAP. Normalmente `993`. |
| `EMAIL_USER` | Sí | Correo o usuario de login. |
| `EMAIL_PASSWORD` | No | Password de app o contraseña IMAP. |
| `OLLAMA_URL` | No | URL local de Ollama. Default: `http://localhost:11434`. |
| `OLLAMA_MODEL` | No | Modelo local usado por la IA. |
| `OLLAMA_NUM_CTX` | No | Tamaño de contexto del modelo. |
| `OLLAMA_EMAIL_LIMIT` | No | Máximo de correos candidatos enviados al modelo. |

## Estructura Actual

```text
.
├── README.md
├── ROADMAP.md
├── .env.example
├── .gitignore
├── app/
│   ├── ai/
│   ├── mail/
│   ├── storage/
│   ├── web/
│   ├── config.py
│   ├── state.py
│   └── server.py
├── docs/
│   ├── COMMITS.MD
│   ├── RELEASE-NOTES.MD
│   └── RELEASE-SCRIPT.MD
└── ui/
    ├── static/
    │   ├── css/
    │   └── js/
    ├── server.py
    ├── index.html
    └── email.html
```

Archivos locales ignorados:

```text
.env
cache.db
__pycache__/
*.pyc
```

## Archivos Principales

- `app/server.py`: punto de entrada del backend HTTP local.
- `app/config.py`: carga de `.env`, rutas y valores de configuración.
- `app/state.py`: estado compartido del proceso local.
- `app/storage/database.py`: caché SQLite de metadatos.
- `app/mail/`: conexión IMAP, carpetas, mensajes, adjuntos y borrado.
- `app/ai/`: selección de correos, prompt, cliente Ollama y parsing.
- `app/web/handlers.py`: rutas HTTP para la UI y la API local.
- `ui/server.py`: wrapper temporal compatible con `python3 ui/server.py`.
- `ui/index.html`: estructura HTML de la pantalla principal.
- `ui/email.html`: estructura HTML de la vista individual de correo.
- `ui/static/css/`: estilos separados por base, layout, lista, chat y detalle.
- `ui/static/js/`: lógica separada por API, fechas, lista, selección, chat, exportación y detalle.
- `ROADMAP.md`: plan de profesionalización del proyecto.
- `docs/`: documentación de convenciones y publicación.

## Troubleshooting

### La app dice que Ollama no responde

Verifica que Ollama esté corriendo:

```bash
ollama list
```

Si no responde, inicia Ollama:

```bash
ollama serve
```

### La IA tarda mucho

Opciones:

- Baja `OLLAMA_EMAIL_LIMIT`.
- Usa un modelo más pequeño como `qwen2.5:7b`.
- Haz búsquedas más específicas antes de preguntarle a la IA.

### No conecta al correo

Revisa:

- `IMAP_HOST`.
- `IMAP_PORT`.
- `EMAIL_USER`.
- Que IMAP esté habilitado en tu proveedor.
- Que estés usando un password de app si tu proveedor lo requiere.

### La UI no abre

Confirma que el servidor esté escuchando:

```bash
lsof -nP -iTCP:8765 -sTCP:LISTEN
```

Si no aparece nada, arranca la app:

```bash
python3 -m app.server
```

### Los correos no se actualizan

La app usa `cache.db`. Si el caché queda inconsistente, detén la app y elimina `cache.db` manualmente solo si entiendes que obligará a sincronizar de nuevo desde IMAP.

## Roadmap

Consulta [ROADMAP.md](ROADMAP.md) para el plan completo. La siguiente etapa importante es separar `ui/server.py` en módulos de backend sin cambiar el comportamiento actual.
