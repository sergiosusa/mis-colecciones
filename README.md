# Mis Colecciones

Sitio estático en **Jekyll** con diseño moderno oscuro para organizar colecciones personales, con carga de datos desde archivos YAML, soporte de imágenes, filtros por campos y sincronización diaria automática desde **Notion**.

## Colecciones iniciales

- **Juegos**: `titulo`, `consola`, `ean`, `serial_number`, `imagen`
- **Funko Pop!**: `numero`, `nombre`, `serie`, `imagen`
- **Consolas**: `nombre`, `imagen`
- **Alienware Arena**: `nombre`, `identificador`, `imagen`
- **Varios**: `nombre`, `identificador`, `detalles`, `imagen`

## Estructura del proyecto

- `_data/collections.yml`: Índice de colecciones y definición de campos filtrables.
- `_data/juegos.yml`, `_data/funko_pop.yml`, `_data/consolas.yml`, `_data/alienware_arena.yml`, `_data/varios.yml`: Elementos de cada colección.
- `colecciones/*.md`: Páginas de cada colección.
- `scripts/sync_notion.py`: Script que consulta Notion y actualiza los archivos YAML en `_data/`.
- `.github/workflows/sync-notion.yml`: GitHub Action programado todos los días a las 06:00 UTC y ejecutable manualmente (`workflow_dispatch`).

## Configuración de GitHub Actions y Notion

En **Settings → Secrets and variables → Actions** del repositorio debes tener configurados estos secretos:

1. `REPO_PUSH_TOKEN`: Ya configurado para hacer push de los cambios sincronizados.
2. `NOTION_TOKEN`: Token de tu integración interna de Notion (`ntn_...` o `secret_...`).
3. Un secreto por cada base de datos de colección (compartidas con tu integración en Notion):
   - `NOTION_DATABASE_JUEGOS` (también acepta `NOTION_DATABASE_ID` como respaldo).
   - `NOTION_DATABASE_FUNKO_POP`
   - `NOTION_DATABASE_CONSOLAS`
   - `NOTION_DATABASE_ALIENWARE_ARENA`
   - `NOTION_DATABASE_VARIOS`

   > Si alguna colección todavía no tiene su secreto configurado, el script la omite y mantiene su archivo YAML actual sin sobrescribirlo.

### Propiedades esperadas en Notion

Cada colección tiene su propia base de datos. El script tolera mayúsculas, minúsculas y tildes:

- Para **Juegos**: `Nombre` / `Título` (Title/Text), `Consola` (Relation/Select/Text), `EAN` (Text), `Serial Number` (Text), `Imagen` (URL / External).
- Para **Funko Pop!**: `Number` / `Número` (Text/Number), `Name` / `Nombre` (Title/Text), `Collection` / `Serie` (Text/Select), `Image` / `Imagen` (URL / Text / External).
- Para **Consolas**: `Nombre` (Title/Text), `La tengo` (Checkbox; solo se sincronizan las marcadas), `Imagen` (URL / External).
- Para **Alienware Arena**: `Name` / `Nombre` (Title/Text), `Identifier` / `Identificador` (Text), `Image` / `Imagen` (URL / Text / External).
- Para **Varios**: `Name` / `Nombre` (Title/Text), `Identifier` / `Identificador` (Text), `Detalles` (Text), `Image` / `Imagen` (URL / Text / External).

## Desarrollo local con Docker

Para levantar el sitio en local con recarga automática:

```bash
docker compose up --build
```

Luego abre [http://localhost:4000](http://localhost:4000) en tu navegador. Los cambios que hagas en los archivos se reflejarán automáticamente.

Para detenerlo:

```bash
docker compose down
```

### Sin Docker (Ruby local)

```bash
bundle install
bundle exec jekyll serve
```
