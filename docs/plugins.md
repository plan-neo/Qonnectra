# Plugin apps

Qonnectra can load additional Django apps without changing its code, for
example the demo data commands of
[qonnectra-demodaten](https://github.com/plan-neo/qonnectra-demodaten).

| Variable | Meaning |
|---|---|
| `QONNECTRA_PLUGIN_PATHS` | Folders Python imports the plugins from, separated by `:` (Linux) or `;` (Windows) |
| `QONNECTRA_EXTRA_APPS` | Django apps to install, comma separated |

## Docker

Mount the plugin into the backend container and set both variables, e.g. in a
`docker-compose.override.yml`:

```yaml
services:
  backend:
    volumes:
      - ../../qonnectra-demodaten:/plugins/qonnectra-demodaten:ro
    environment:
      - QONNECTRA_PLUGIN_PATHS=/plugins/qonnectra-demodaten
      - QONNECTRA_EXTRA_APPS=qonnectra_demo
```

After a restart the plugin's management commands are available, e.g.
`docker exec qonnectra_backend_dev python manage.py create_kiel_altstadt_testproject`.

Plugins run with the full rights of the backend: only install plugins you trust.
