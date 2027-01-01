#!/usr/bin/env python3
"""
Sincroniza bases de datos de Notion (una por colección) con los archivos YAML de Jekyll en _data/.
"""

import os
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests
import yaml

NOTION_API_VERSION = "2022-06-28"
ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "_data"

COLLECTION_ENV_MAP: Dict[str, Tuple[str, ...]] = {
    "consolas": ("NOTION_DATABASE_CONSOLAS",),
    "juegos": ("NOTION_DATABASE_JUEGOS", "NOTION_DATABASE_ID"),
    "funko_pop": ("NOTION_DATABASE_FUNKO_POP",),
    "alienware_arena": ("NOTION_DATABASE_ALIENWARE_ARENA",),
    "varios": ("NOTION_DATABASE_VARIOS",),
}


def normalize_key(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text or "")
    without_accents = "".join(c for c in nfkd if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", without_accents).strip().lower()


def extract_page_title(page: Dict[str, Any]) -> str:
    props = page.get("properties") or {}
    for prop in props.values():
        if isinstance(prop, dict) and prop.get("type") == "title":
            return extract_plain_text(prop)
    return ""


def resolve_page_title(
    page_id: str,
    token: Optional[str] = None,
    cache: Optional[Dict[str, str]] = None,
) -> str:
    if cache is not None and page_id in cache:
        return cache[page_id]
    if not token:
        return ""

    url = f"https://api.notion.com/v1/pages/{page_id}"
    headers = {
        "Authorization": f"Bearer {token}",
        "Notion-Version": NOTION_API_VERSION,
    }
    try:
        resp = requests.get(url, headers=headers, timeout=30)
        resp.raise_for_status()
        title = extract_page_title(resp.json())
    except requests.RequestException as exc:
        print(f"Aviso: no se pudo resolver la página relacionada '{page_id}': {exc}", file=sys.stderr)
        title = ""

    if cache is not None:
        cache[page_id] = title
    return title


def extract_plain_text(
    prop: Optional[Dict[str, Any]],
    token: Optional[str] = None,
    page_cache: Optional[Dict[str, str]] = None,
) -> str:
    if not prop:
        return ""
    ptype = prop.get("type")
    if ptype in ("title", "rich_text"):
        parts = prop.get(ptype) or []
        return "".join(part.get("plain_text", "") for part in parts).strip()
    if ptype == "number":
        val = prop.get("number")
        return "" if val is None else str(int(val) if isinstance(val, float) and val.is_integer() else val)
    if ptype == "select":
        sel = prop.get("select")
        return (sel.get("name") or "").strip() if sel else ""
    if ptype == "multi_select":
        items = prop.get("multi_select") or []
        return ", ".join((item.get("name") or "").strip() for item in items if item.get("name"))
    if ptype == "url":
        return (prop.get("url") or "").strip()
    if ptype == "relation":
        relations = prop.get("relation") or []
        titles: List[str] = []
        for rel in relations:
            rel_id = rel.get("id")
            if not rel_id:
                continue
            title = resolve_page_title(rel_id, token=token, cache=page_cache)
            if title:
                titles.append(title)
        return ", ".join(titles)
    return ""


def get_prop(props: Dict[str, Any], *aliases: str) -> Optional[Dict[str, Any]]:
    normalized = {normalize_key(k): v for k, v in props.items()}
    for alias in aliases:
        if alias in normalized:
            return normalized[alias]
    return None


def resolve_image(page: Dict[str, Any]) -> str:
    props = page.get("properties") or {}
    img_prop = get_prop(props, "imagen", "image", "foto", "portada", "cover")

    if img_prop:
        ptype = img_prop.get("type")
        if ptype == "url" and img_prop.get("url"):
            return img_prop["url"].strip()
        if ptype in ("rich_text", "title"):
            text_url = extract_plain_text(img_prop).strip()
            if text_url:
                return text_url
        if ptype == "files":
            files = img_prop.get("files") or []
            if files:
                first = files[0]
                if first.get("type") == "external":
                    return (first.get("external") or {}).get("url", "").strip()

    cover = page.get("cover")
    if cover and cover.get("type") == "external":
        return (cover.get("external") or {}).get("url", "").strip()

    return ""


def query_database(token: str, database_id: str, collection_key: str = "") -> List[Dict[str, Any]]:
    url = f"https://api.notion.com/v1/databases/{database_id}/query"
    headers = {
        "Authorization": f"Bearer {token}",
        "Notion-Version": NOTION_API_VERSION,
        "Content-Type": "application/json",
    }

    pages: List[Dict[str, Any]] = []
    payload: Dict[str, Any] = {"page_size": 100}

    while True:
        resp = requests.post(url, headers=headers, json=payload, timeout=30)
        if not resp.ok:
            label = f" para '{collection_key}'" if collection_key else ""
            print(
                f"Error de Notion ({resp.status_code}){label}: {resp.text}",
                file=sys.stderr,
            )
            if resp.status_code == 404:
                print(
                    "Pista: asegúrate de que la base de datos original esté conectada con tu integración "
                    "en Notion (··· -> Connections) y de que el secreto contenga el ID de 32 caracteres "
                    "de la base de datos (no el de una vista '?v=' ni una vista enlazada).",
                    file=sys.stderr,
                )
        resp.raise_for_status()
        data = resp.json()
        pages.extend(data.get("results") or [])
        if not data.get("has_more"):
            break
        payload["start_cursor"] = data.get("next_cursor")

    return pages


def extract_checkbox(prop: Optional[Dict[str, Any]]) -> Optional[bool]:
    if not prop or prop.get("type") != "checkbox":
        return None
    return bool(prop.get("checkbox"))


def should_include_page(page: Dict[str, Any], collection_key: str) -> bool:
    props = page.get("properties") or {}
    if collection_key == "consolas":
        owned = extract_checkbox(
            get_prop(props, "la tengo", "tengo", "en coleccion", "owned", "en posesion")
        )
        if owned is not None:
            return owned
    return True


def build_item(
    page: Dict[str, Any],
    collection_key: str,
    token: Optional[str] = None,
    page_cache: Optional[Dict[str, str]] = None,
) -> Dict[str, str]:
    props = page.get("properties") or {}
    imagen = resolve_image(page)

    if collection_key == "juegos":
        titulo = extract_plain_text(
            get_prop(props, "nombre", "name", "titulo", "title"),
            token=token,
            page_cache=page_cache,
        )
        consola = extract_plain_text(
            get_prop(props, "consola", "console", "plataforma", "platform"),
            token=token,
            page_cache=page_cache,
        )
        ean = extract_plain_text(
            get_prop(props, "ean", "codigo de barras", "barcode"),
            token=token,
            page_cache=page_cache,
        )
        serial_number = extract_plain_text(
            get_prop(props, "serial number", "serial_number", "numero de serie", "serial"),
            token=token,
            page_cache=page_cache,
        )
        return {
            "titulo": titulo,
            "consola": consola,
            "ean": ean,
            "serial_number": serial_number,
            "imagen": imagen,
        }

    if collection_key == "funko_pop":
        numero = extract_plain_text(get_prop(props, "numero", "number", "num", "#"), token=token, page_cache=page_cache)
        nombre = extract_plain_text(get_prop(props, "nombre", "name", "titulo", "title"), token=token, page_cache=page_cache)
        serie = extract_plain_text(
            get_prop(props, "collection", "coleccion", "serie", "series", "franquicia", "franchise"),
            token=token,
            page_cache=page_cache,
        )
        return {"numero": numero, "nombre": nombre, "serie": serie, "imagen": imagen}

    if collection_key == "consolas":
        nombre = extract_plain_text(get_prop(props, "nombre", "name", "titulo", "title", "consola"), token=token, page_cache=page_cache)
        return {"nombre": nombre, "imagen": imagen}

    if collection_key == "alienware_arena":
        nombre = extract_plain_text(get_prop(props, "nombre", "name", "titulo", "title"), token=token, page_cache=page_cache)
        identificador = extract_plain_text(
            get_prop(props, "identifier", "identificador", "id", "codigo"),
            token=token,
            page_cache=page_cache,
        )
        return {"nombre": nombre, "identificador": identificador, "imagen": imagen}

    if collection_key == "varios":
        nombre = extract_plain_text(get_prop(props, "nombre", "name", "titulo", "title"), token=token, page_cache=page_cache)
        identificador = extract_plain_text(
            get_prop(props, "identifier", "identificador", "id", "codigo"),
            token=token,
            page_cache=page_cache,
        )
        detalles = extract_plain_text(
            get_prop(props, "detalles", "detalle", "details", "descripcion", "description", "notas", "notes"),
            token=token,
            page_cache=page_cache,
        )
        return {"nombre": nombre, "identificador": identificador, "detalles": detalles, "imagen": imagen}

    return {}


def item_identity(collection_key: str, item: Dict[str, Any]) -> Tuple[str, ...]:
    if collection_key == "juegos":
        return (
            normalize_key(str(item.get("titulo") or "")),
            normalize_key(str(item.get("consola") or "")),
        )
    if collection_key == "funko_pop":
        return (
            normalize_key(str(item.get("numero") or "")),
            normalize_key(str(item.get("nombre") or "")),
        )
    if collection_key == "consolas":
        return (normalize_key(str(item.get("nombre") or "")),)
    if collection_key in ("alienware_arena", "varios"):
        return (
            normalize_key(str(item.get("identificador") or "")),
            normalize_key(str(item.get("nombre") or "")),
        )
    return tuple(normalize_key(str(v)) for k, v in sorted(item.items()) if k != "imagen")


def load_existing_images(output_file: Path, collection_key: str) -> Dict[Tuple[str, ...], str]:
    if not output_file.exists():
        return {}
    try:
        with output_file.open("r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh) or []
    except (OSError, yaml.YAMLError):
        return {}
    if not isinstance(data, list):
        return {}

    images: Dict[Tuple[str, ...], str] = {}
    for entry in data:
        if not isinstance(entry, dict):
            continue
        img = str(entry.get("imagen") or "").strip()
        if img:
            images[item_identity(collection_key, entry)] = img
    return images


def sort_items(collection_key: str, items: List[Dict[str, str]]) -> None:
    if collection_key == "juegos":
        items.sort(key=lambda x: (x["consola"].lower(), x["titulo"].lower()))
    elif collection_key == "funko_pop":
        items.sort(key=lambda x: (x["serie"].lower(), x["numero"].zfill(6), x["nombre"].lower()))
    elif collection_key == "consolas":
        items.sort(key=lambda x: x["nombre"].lower())
    elif collection_key in ("alienware_arena", "varios"):
        items.sort(key=lambda x: (x["nombre"].lower(), x["identificador"].lower()))


def normalize_database_id(raw: str) -> str:
    cleaned = raw.strip().strip('"').strip("'").split("?", 1)[0].split("#", 1)[0]
    match = re.search(
        r"([0-9a-fA-F]{32}|[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})$",
        cleaned.rstrip("/"),
    )
    if match:
        return match.group(1)
    return cleaned


def resolve_database_id(env_names: Tuple[str, ...]) -> str:
    for env_name in env_names:
        value = os.environ.get(env_name, "").strip()
        if value:
            return normalize_database_id(value)
    return ""


def main() -> int:
    token = os.environ.get("NOTION_TOKEN", "").strip()
    if not token:
        print("Error: NOTION_TOKEN es obligatorio.", file=sys.stderr)
        return 1

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    synced_any = False
    page_cache: Dict[str, str] = {}

    for col_key, env_names in COLLECTION_ENV_MAP.items():
        database_id = resolve_database_id(env_names)
        if not database_id:
            print(f"Omitiendo '{col_key}': no hay ID configurado ({' / '.join(env_names)}).")
            continue

        print(f"Sincronizando '{col_key}'...")
        pages = query_database(token, database_id, collection_key=col_key)
        for page in pages:
            page_id = page.get("id")
            if page_id and page_id not in page_cache:
                title = extract_page_title(page)
                if title:
                    page_cache[page_id] = title

        output_file = DATA_DIR / f"{col_key}.yml"
        existing_images = load_existing_images(output_file, col_key)
        items: List[Dict[str, str]] = []

        for page in pages:
            if page.get("archived"):
                continue
            if not should_include_page(page, col_key):
                continue
            item = build_item(page, col_key, token=token, page_cache=page_cache)
            if not item.get("imagen"):
                item["imagen"] = existing_images.get(item_identity(col_key, item), "")
            if any(v for k, v in item.items() if k != "imagen"):
                items.append(item)

        sort_items(col_key, items)

        with output_file.open("w", encoding="utf-8") as fh:
            yaml.safe_dump(items, fh, allow_unicode=True, sort_keys=False, default_flow_style=False)
        print(f"Sincronizados {len(items)} elementos en {output_file.relative_to(ROOT_DIR)}")
        synced_any = True

    if not synced_any:
        print(
            "Aviso: no se configuró ningún ID de base de datos de Notion; "
            "se omitieron todas las colecciones."
        )

    return 0


if __name__ == "__main__":
    sys.exit(main())
