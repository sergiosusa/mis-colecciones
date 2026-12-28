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
    "juegos": ("NOTION_DATABASE_JUEGOS", "NOTION_DATABASE_ID"),
    "funko_pop": ("NOTION_DATABASE_FUNKO_POP",),
    "consolas": ("NOTION_DATABASE_CONSOLAS",),
}


def normalize_key(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text or "")
    without_accents = "".join(c for c in nfkd if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", without_accents).strip().lower()


def extract_plain_text(prop: Optional[Dict[str, Any]]) -> str:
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


def query_database(token: str, database_id: str) -> List[Dict[str, Any]]:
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
        resp.raise_for_status()
        data = resp.json()
        pages.extend(data.get("results") or [])
        if not data.get("has_more"):
            break
        payload["start_cursor"] = data.get("next_cursor")

    return pages


def build_item(page: Dict[str, Any], collection_key: str) -> Dict[str, str]:
    props = page.get("properties") or {}
    imagen = resolve_image(page)

    if collection_key == "juegos":
        titulo = extract_plain_text(get_prop(props, "titulo", "title", "nombre", "name"))
        consola = extract_plain_text(get_prop(props, "consola", "console", "plataforma", "platform"))
        return {"titulo": titulo, "consola": consola, "imagen": imagen}

    if collection_key == "funko_pop":
        numero = extract_plain_text(get_prop(props, "numero", "number", "num", "#"))
        nombre = extract_plain_text(get_prop(props, "nombre", "name", "titulo", "title"))
        serie = extract_plain_text(get_prop(props, "serie", "series", "franquicia", "franchise"))
        return {"numero": numero, "nombre": nombre, "serie": serie, "imagen": imagen}

    if collection_key == "consolas":
        nombre = extract_plain_text(get_prop(props, "nombre", "name", "titulo", "title", "consola"))
        return {"nombre": nombre, "imagen": imagen}

    return {}


def sort_items(collection_key: str, items: List[Dict[str, str]]) -> None:
    if collection_key == "juegos":
        items.sort(key=lambda x: (x["titulo"].lower(), x["consola"].lower()))
    elif collection_key == "funko_pop":
        items.sort(key=lambda x: (x["serie"].lower(), x["numero"].zfill(6), x["nombre"].lower()))
    elif collection_key == "consolas":
        items.sort(key=lambda x: x["nombre"].lower())


def resolve_database_id(env_names: Tuple[str, ...]) -> str:
    for env_name in env_names:
        value = os.environ.get(env_name, "").strip()
        if value:
            return value
    return ""


def main() -> int:
    token = os.environ.get("NOTION_TOKEN", "").strip()
    if not token:
        print("Error: NOTION_TOKEN es obligatorio.", file=sys.stderr)
        return 1

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    synced_any = False

    for col_key, env_names in COLLECTION_ENV_MAP.items():
        database_id = resolve_database_id(env_names)
        if not database_id:
            print(f"Omitiendo '{col_key}': no hay ID configurado ({' / '.join(env_names)}).")
            continue

        pages = query_database(token, database_id)
        items: List[Dict[str, str]] = []

        for page in pages:
            if page.get("archived"):
                continue
            item = build_item(page, col_key)
            if any(v for k, v in item.items() if k != "imagen"):
                items.append(item)

        sort_items(col_key, items)

        output_file = DATA_DIR / f"{col_key}.yml"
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
