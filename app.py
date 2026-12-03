import json
import sqlite3
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Optional

import ijson
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from starlette.requests import Request

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "brewfather.db"

app = FastAPI(title="Brewfather Backup Reader & Printer")
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
STATIC_DIR = BASE_DIR / "static"
STATIC_DIR.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> Response:
    svg_path = STATIC_DIR / "copper-mug.svg"
    if svg_path.exists():
        return FileResponse(path=str(svg_path), media_type="image/svg+xml")
    return Response(status_code=204)



def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS recipes (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                style_name TEXT DEFAULT '',
                style_code TEXT DEFAULT '',
                author TEXT DEFAULT '',
                type TEXT DEFAULT '',
                batch_size REAL,
                og REAL,
                fg REAL,
                abv REAL,
                ibu REAL,
                color REAL,
                updated_ms INTEGER DEFAULT 0,
                search_text TEXT DEFAULT '',
                raw_json TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS batches (
                id TEXT PRIMARY KEY,
                batch_no INTEGER,
                name TEXT NOT NULL,
                recipe_name TEXT DEFAULT '',
                style_name TEXT DEFAULT '',
                brewer TEXT DEFAULT '',
                status TEXT DEFAULT '',
                brew_date_ms INTEGER DEFAULT 0,
                updated_ms INTEGER DEFAULT 0,
                measured_og REAL,
                measured_fg REAL,
                measured_abv REAL,
                search_text TEXT DEFAULT '',
                raw_json TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS meta (
                key TEXT PRIMARY KEY,
                value TEXT
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_recipes_name ON recipes(name)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_batches_no ON batches(batch_no DESC)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_batches_status ON batches(status)")
        conn.commit()


def normalize_json_value(val: Any) -> Any:
    if isinstance(val, Decimal):
        return float(val)
    if isinstance(val, dict):
        return {k: normalize_json_value(v) for k, v in val.items()}
    if isinstance(val, list):
        return [normalize_json_value(item) for item in val]
    return val


def to_float_or_none(val: Any) -> Optional[float]:
    if val is None or val == "":
        return None
    if isinstance(val, Decimal):
        return float(val)
    try:
        return float(val)
    except (ValueError, TypeError):
        return None


def extract_recipe_color_ebc(r: dict[str, Any]) -> Optional[float]:
    if not isinstance(r, dict):
        return None
    inner_data = r.get("data") if isinstance(r.get("data"), dict) else {}
    style = r.get("style") if isinstance(r.get("style"), dict) else {}
    for candidate in (
        r.get("color"),
        inner_data.get("color"),
        style.get("color"),
    ):
        val = to_float_or_none(candidate)
        if val is not None:
            return val
    return None


def extract_batch_color_ebc(b: dict[str, Any]) -> Optional[float]:
    if not isinstance(b, dict):
        return None
    rec = b.get("recipe") if isinstance(b.get("recipe"), dict) else {}
    for candidate in (
        b.get("estimatedColor"),
        b.get("color"),
        extract_recipe_color_ebc(rec),
    ):
        val = to_float_or_none(candidate)
        if val is not None:
            return val
    return None


def parse_timestamp_ms(val: Any) -> int:
    if val is None:
        return 0
    if isinstance(val, Decimal):
        val = float(val)
    if isinstance(val, (int, float)):
        return int(val * 1000) if 0 < val < 10_000_000_000 else int(val)
    if isinstance(val, dict):
        secs = val.get("seconds")
        if isinstance(secs, Decimal):
            secs = float(secs)
        if isinstance(secs, (int, float)):
            ns = val.get("nanoseconds") or 0
            if isinstance(ns, Decimal):
                ns = float(ns)
            return int(secs) * 1000 + int(ns) // 1_000_000
    if isinstance(val, str) and val.strip():
        try:
            dt = datetime.fromisoformat(val.replace("Z", "+00:00"))
            return int(dt.timestamp() * 1000)
        except ValueError:
            return 0
    return 0


def format_date_ms(ms: int) -> str:
    if not ms:
        return "—"
    try:
        dt = datetime.fromtimestamp(ms / 1000, tz=timezone.utc).astimezone()
        return dt.strftime("%d-%m-%Y")
    except Exception:
        return "—"


def format_attenuation_display(att_val: Any) -> str:
    if att_val is None:
        return "—"
    try:
        num = float(att_val)
        pct = num * 100 if 0 < num <= 1 else num
        return f"{pct:.1f}%"
    except (ValueError, TypeError):
        return "—"


def build_recipe_search_text(r: dict[str, Any]) -> str:
    parts: list[str] = [
        str(r.get("name") or ""),
        str(r.get("author") or ""),
        str(r.get("type") or ""),
        str(r.get("notes") or ""),
    ]
    style = r.get("style") or {}
    if isinstance(style, dict):
        parts.extend([
            str(style.get("name") or ""),
            str(style.get("category") or ""),
            f"{style.get('categoryNumber') or ''}{style.get('styleLetter') or ''}",
        ])
    for arr_key in ("fermentables", "hops", "yeasts", "miscs"):
        for item in r.get(arr_key) or []:
            if isinstance(item, dict):
                parts.extend([
                    str(item.get("name") or ""),
                    str(item.get("supplier") or ""),
                    str(item.get("laboratory") or ""),
                    str(item.get("use") or ""),
                ])
    return " ".join(p for p in parts if p).lower()


def build_batch_search_text(b: dict[str, Any]) -> str:
    rec = b.get("recipe") if isinstance(b.get("recipe"), dict) else {}
    style = rec.get("style") if isinstance(rec.get("style"), dict) else {}
    parts: list[str] = [
        str(b.get("name") or ""),
        f"#{b.get('batchNo')}" if b.get("batchNo") is not None else "",
        str(b.get("batchNo") or ""),
        str(b.get("brewer") or ""),
        str(b.get("status") or ""),
        str(b.get("batchNotes") or ""),
        str(rec.get("name") or ""),
        str(rec.get("notes") or ""),
        str(style.get("name") or ""),
        str(style.get("category") or ""),
    ]
    for arr_key in ("batchFermentables", "batchHops", "batchYeasts", "batchMiscs"):
        for item in b.get(arr_key) or []:
            if isinstance(item, dict):
                parts.append(str(item.get("name") or ""))
    for arr_key in ("fermentables", "hops", "yeasts", "miscs"):
        for item in rec.get(arr_key) or []:
            if isinstance(item, dict):
                parts.append(str(item.get("name") or ""))
    return " ".join(p for p in parts if p).lower()


def sanitize_batch_for_storage(b: dict[str, Any]) -> dict[str, Any]:
    """Strip bulky device/event/reading blobs while keeping clean brewing & recipe data."""
    cleaned = dict(b)
    cleaned.pop("devices", None)
    cleaned.pop("events", None)
    cleaned.pop("readings", None)
    return cleaned


def upsert_recipe(conn: sqlite3.Connection, idx: int, r: dict[str, Any]) -> None:
    rid = str(r.get("_id") or f"recipe_{idx}")
    name = str(r.get("name") or "Untitled Recipe").strip()
    style = r.get("style") if isinstance(r.get("style"), dict) else {}
    style_name = str(style.get("name") or "")
    cat_num = style.get("categoryNumber") or ""
    style_let = style.get("styleLetter") or ""
    style_code = f"{cat_num}{style_let}".strip()
    updated_ms = parse_timestamp_ms(r.get("_timestamp_ms") or r.get("_timestamp"))
    search_text = build_recipe_search_text(r)
    normalized = normalize_json_value(r)

    conn.execute(
        """
        INSERT INTO recipes (
            id, name, style_name, style_code, author, type,
            batch_size, og, fg, abv, ibu, color,
            updated_ms, search_text, raw_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            name=excluded.name,
            style_name=excluded.style_name,
            style_code=excluded.style_code,
            author=excluded.author,
            type=excluded.type,
            batch_size=excluded.batch_size,
            og=excluded.og,
            fg=excluded.fg,
            abv=excluded.abv,
            ibu=excluded.ibu,
            color=excluded.color,
            updated_ms=excluded.updated_ms,
            search_text=excluded.search_text,
            raw_json=excluded.raw_json
        """,
        (
            rid,
            name,
            style_name,
            style_code,
            str(r.get("author") or ""),
            str(r.get("type") or ""),
            to_float_or_none(r.get("batchSize")),
            to_float_or_none(r.get("og")),
            to_float_or_none(r.get("fg")),
            to_float_or_none(r.get("abv")),
            to_float_or_none(r.get("ibu")),
            extract_recipe_color_ebc(r),
            updated_ms,
            search_text,
            json.dumps(normalized, ensure_ascii=False, default=str),
        ),
    )


def upsert_batch(conn: sqlite3.Connection, idx: int, b: dict[str, Any]) -> None:
    bid = str(b.get("_id") or f"batch_{idx}")
    batch_no = b.get("batchNo")
    try:
        batch_no_int = int(batch_no) if batch_no is not None else None
    except (ValueError, TypeError):
        batch_no_int = None

    name = str(b.get("name") or "Untitled Batch").strip()
    rec = b.get("recipe") if isinstance(b.get("recipe"), dict) else {}
    recipe_name = str(rec.get("name") or "").strip()
    style = rec.get("style") if isinstance(rec.get("style"), dict) else {}
    style_name = str(style.get("name") or "")
    brew_date_ms = parse_timestamp_ms(b.get("brewDate") or b.get("fermentationStartDate"))
    updated_ms = parse_timestamp_ms(b.get("_timestamp_ms") or b.get("_timestamp"))
    search_text = build_batch_search_text(b)
    cleaned = normalize_json_value(sanitize_batch_for_storage(b))

    conn.execute(
        """
        INSERT INTO batches (
            id, batch_no, name, recipe_name, style_name, brewer, status,
            brew_date_ms, updated_ms, measured_og, measured_fg, measured_abv,
            search_text, raw_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            batch_no=excluded.batch_no,
            name=excluded.name,
            recipe_name=excluded.recipe_name,
            style_name=excluded.style_name,
            brewer=excluded.brewer,
            status=excluded.status,
            brew_date_ms=excluded.brew_date_ms,
            updated_ms=excluded.updated_ms,
            measured_og=excluded.measured_og,
            measured_fg=excluded.measured_fg,
            measured_abv=excluded.measured_abv,
            search_text=excluded.search_text,
            raw_json=excluded.raw_json
        """,
        (
            bid,
            batch_no_int,
            name,
            recipe_name,
            style_name,
            str(b.get("brewer") or ""),
            str(b.get("status") or ""),
            brew_date_ms,
            updated_ms,
            to_float_or_none(b.get("measuredOg")),
            to_float_or_none(b.get("measuredFg")),
            to_float_or_none(b.get("measuredAbv")),
            search_text,
            json.dumps(cleaned, ensure_ascii=False, default=str),
        ),
    )


def import_json_file(file_path_str: str) -> dict[str, Any]:
    path = Path(file_path_str.strip().strip('"').strip("'"))
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"File not found: {path}")

    recipe_count = 0
    batch_count = 0

    with get_db() as conn:
        with open(path, "rb") as f:
            top_keys = set()
            for prefix, event, value in ijson.parse(f):
                if prefix == "" and event == "map_key":
                    top_keys.add(value)
                elif prefix == "data" and event == "map_key":
                    top_keys.add(f"data.{value}")

        if "data.recipes" in top_keys or "data.batches" in top_keys:
            if "data.recipes" in top_keys:
                with open(path, "rb") as f:
                    for idx, item in enumerate(ijson.items(f, "data.recipes.item")):
                        if isinstance(item, dict):
                            upsert_recipe(conn, idx, item)
                            recipe_count += 1
            if "data.batches" in top_keys:
                with open(path, "rb") as f:
                    for idx, item in enumerate(ijson.items(f, "data.batches.item")):
                        if isinstance(item, dict):
                            upsert_batch(conn, idx, item)
                            batch_count += 1
        elif "recipes" in top_keys or "batches" in top_keys:
            if "recipes" in top_keys:
                with open(path, "rb") as f:
                    for idx, item in enumerate(ijson.items(f, "recipes.item")):
                        if isinstance(item, dict):
                            upsert_recipe(conn, idx, item)
                            recipe_count += 1
            if "batches" in top_keys:
                with open(path, "rb") as f:
                    for idx, item in enumerate(ijson.items(f, "batches.item")):
                        if isinstance(item, dict):
                            upsert_batch(conn, idx, item)
                            batch_count += 1
        else:
            with open(path, "r", encoding="utf-8") as f:
                obj = json.load(f)
            if isinstance(obj, dict):
                if obj.get("_type") == "batch" or "batchNo" in obj or "batchFermentables" in obj:
                    upsert_batch(conn, 0, obj)
                    batch_count = 1
                else:
                    upsert_recipe(conn, 0, obj)
                    recipe_count = 1

        conn.execute(
            "INSERT INTO meta(key, value) VALUES('last_import_path', ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (str(path),),
        )
        conn.execute(
            "INSERT INTO meta(key, value) VALUES('last_import_at', ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (datetime.now().strftime("%d-%m-%Y %H:%M:%S"),),
        )
        conn.commit()

    return {
        "file": str(path),
        "recipes_imported": recipe_count,
        "batches_imported": batch_count,
    }


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.get("/", response_class=HTMLResponse)
def home(request: Request) -> HTMLResponse:
    with get_db() as conn:
        r_total = conn.execute("SELECT COUNT(*) FROM recipes").fetchone()[0]
        b_total = conn.execute("SELECT COUNT(*) FROM batches").fetchone()[0]
        last_path_row = conn.execute("SELECT value FROM meta WHERE key='last_import_path'").fetchone()
        last_at_row = conn.execute("SELECT value FROM meta WHERE key='last_import_at'").fetchone()
        statuses = [
            row[0]
            for row in conn.execute(
                "SELECT DISTINCT status FROM batches WHERE status != '' ORDER BY status"
            ).fetchall()
        ]
    context = {
        "recipe_count": r_total,
        "batch_count": b_total,
        "last_import_path": last_path_row[0] if last_path_row else "",
        "last_import_at": last_at_row[0] if last_at_row else "Never",
        "statuses": statuses,
    }
    return templates.TemplateResponse(request=request, name="index.html", context=context)

from fastapi.responses import Response

@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> Response:
    return Response(status_code=204)
    
@app.post("/api/import")
def api_import(payload: dict[str, str]) -> dict[str, Any]:
    file_path = payload.get("file_path", "")
    try:
        return import_json_file(file_path)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Import failed: {exc}")


@app.get("/api/stats")
def api_stats() -> dict[str, Any]:
    with get_db() as conn:
        r_total = conn.execute("SELECT COUNT(*) FROM recipes").fetchone()[0]
        b_total = conn.execute("SELECT COUNT(*) FROM batches").fetchone()[0]
        last_path_row = conn.execute("SELECT value FROM meta WHERE key='last_import_path'").fetchone()
        last_at_row = conn.execute("SELECT value FROM meta WHERE key='last_import_at'").fetchone()
        statuses = [
            row[0]
            for row in conn.execute(
                "SELECT DISTINCT status FROM batches WHERE status != '' ORDER BY status"
            ).fetchall()
        ]
    return {
        "recipe_count": r_total,
        "batch_count": b_total,
        "last_import_path": last_path_row[0] if last_path_row else "",
        "last_import_at": last_at_row[0] if last_at_row else "Never",
        "statuses": statuses,
    }


@app.get("/api/recipes")
def list_recipes(
    q: str = Query(default=""),
    limit: int = Query(default=200, ge=1, le=1000),
) -> list[dict[str, Any]]:
    terms = [t.strip().lower() for t in q.split() if t.strip()]
    sql = (
        "SELECT id, name, style_name, style_code, author, type, batch_size, "
        "og, abv, ibu, color, updated_ms, search_text FROM recipes"
    )
    params: list[Any] = []
    if terms:
        clauses = ["search_text LIKE ?"] * len(terms)
        sql += " WHERE " + " AND ".join(clauses)
        params.extend([f"%{t}%" for t in terms])
    sql += " ORDER BY updated_ms DESC, name ASC LIMIT ?"
    params.append(limit)

    with get_db() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [
        {
            "id": row["id"],
            "name": row["name"],
            "style_name": row["style_name"],
            "style_code": row["style_code"],
            "author": row["author"],
            "type": row["type"],
            "batch_size": row["batch_size"],
            "og": row["og"],
            "abv": row["abv"],
            "ibu": row["ibu"],
            "color": row["color"],
            "updated_date": format_date_ms(row["updated_ms"] or 0),
        }
        for row in rows
    ]


@app.get("/api/batches")
def list_batches(
    q: str = Query(default=""),
    status: str = Query(default=""),
    limit: int = Query(default=250, ge=1, le=1000),
) -> list[dict[str, Any]]:
    terms = [t.strip().lower() for t in q.split() if t.strip()]
    sql = (
        "SELECT id, batch_no, name, recipe_name, style_name, brewer, status, "
        "brew_date_ms, measured_og, measured_fg, measured_abv, search_text FROM batches"
    )
    clauses: list[str] = []
    params: list[Any] = []
    if status:
        clauses.append("status = ?")
        params.append(status)
    for t in terms:
        clauses.append("search_text LIKE ?")
        params.append(f"%{t}%")
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY COALESCE(batch_no, -1) DESC, brew_date_ms DESC LIMIT ?"
    params.append(limit)

    with get_db() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [
        {
            "id": row["id"],
            "batch_no": row["batch_no"],
            "name": row["name"],
            "recipe_name": row["recipe_name"],
            "style_name": row["style_name"],
            "brewer": row["brewer"],
            "status": row["status"],
            "brew_date": format_date_ms(row["brew_date_ms"] or 0),
            "measured_og": row["measured_og"],
            "measured_fg": row["measured_fg"],
            "measured_abv": row["measured_abv"],
        }
        for row in rows
    ]


@app.get("/api/recipes/{recipe_id}")
def get_recipe(recipe_id: str) -> dict[str, Any]:
    with get_db() as conn:
        row = conn.execute("SELECT raw_json FROM recipes WHERE id = ?", (recipe_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Recipe not found")
    data = json.loads(row["raw_json"])
    resolved_ebc = extract_recipe_color_ebc(data)
    if resolved_ebc is not None:
        data["color"] = resolved_ebc
    data["_formatted_updated"] = format_date_ms(
        parse_timestamp_ms(data.get("_timestamp_ms") or data.get("_timestamp"))
    )
    data["_formatted_attenuation"] = format_attenuation_display(data.get("attenuation"))
    return data


@app.get("/api/batches/{batch_id}")
def get_batch(batch_id: str) -> dict[str, Any]:
    with get_db() as conn:
        row = conn.execute("SELECT raw_json FROM batches WHERE id = ?", (batch_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Batch not found")
    data = json.loads(row["raw_json"])
    resolved_ebc = extract_batch_color_ebc(data)
    if resolved_ebc is not None:
        data["_resolved_color_ebc"] = resolved_ebc
    data["_formatted_brew_date"] = format_date_ms(
        parse_timestamp_ms(data.get("brewDate") or data.get("fermentationStartDate"))
    )
    data["_formatted_bottling_date"] = format_date_ms(parse_timestamp_ms(data.get("bottlingDate")))
    data["_formatted_attenuation"] = format_attenuation_display(data.get("measuredAttenuation"))

    status_logs = []
    if isinstance(data.get("notes"), list):
        for n in data["notes"]:
            if isinstance(n, dict):
                status_logs.append({
                    "status": n.get("status") or n.get("type") or "",
                    "note": n.get("note") or "",
                    "date": format_date_ms(parse_timestamp_ms(n.get("timestamp"))),
                })
    data["_status_logs"] = status_logs

    rec = data.get("recipe") if isinstance(data.get("recipe"), dict) else {}
    ferm = rec.get("fermentation") if isinstance(rec.get("fermentation"), dict) else {}
    formatted_steps = []
    for st in ferm.get("steps") or []:
        if isinstance(st, dict):
            s_copy = dict(st)
            s_copy["_actual_date"] = (
                format_date_ms(parse_timestamp_ms(st.get("actualTime")))
                if st.get("actualTime")
                else ""
            )
            formatted_steps.append(s_copy)
    data["_fermentation_steps"] = formatted_steps
    return data