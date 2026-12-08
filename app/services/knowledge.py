import html
import os
import re
import sqlite3
import tempfile
import markdown
from markdown.treeprocessors import Treeprocessor
from markdown.extensions import Extension
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List, Optional
from app.config import settings
from app.database import get_db_connection

# --- Safe Markdown rendering -------------------------------------------------
# Vault content can originate from external sources or the VPS worker and must be
# treated as untrusted. Raw HTML is disabled and link/image URLs are allow-listed.
_SAFE_URL_RE = re.compile(r"^(https?:|mailto:|#|/(?!/)|\./|\.\./|[\w\-./]+$)", re.IGNORECASE)


class _UrlSanitizer(Treeprocessor):
    def run(self, root):
        for el in root.iter():
            for attr in ("href", "src"):
                val = el.get(attr)
                if val is None:
                    continue
                cleaned = "".join(ch for ch in val if ch.isprintable() and not ch.isspace())
                if not _SAFE_URL_RE.match(cleaned):
                    el.set(attr, "#unsafe-url-removed")
        return root


class _SafeMarkdownExtension(Extension):
    def extendMarkdown(self, md):
        # Treat raw HTML blocks and inline HTML as literal text (escaped on output).
        md.preprocessors.deregister("html_block")
        md.inlinePatterns.deregister("html")
        md.treeprocessors.register(_UrlSanitizer(md), "qc_url_sanitizer", 0)


def render_markdown_safe(text: str) -> str:
    """Render untrusted Markdown to HTML with raw HTML disabled and unsafe URLs removed."""
    return markdown.markdown(
        text,
        extensions=["tables", "fenced_code", "nl2br", _SafeMarkdownExtension()],
    )


def _iter_vault_markdown(cat_dir: Path, base_resolved: Optional[Path] = None):
    """Yield non-symlink Markdown files confined strictly under base_resolved / cat_dir."""
    root_res = (base_resolved or settings.knowledge_dir).resolve()
    for file in cat_dir.rglob("*.md"):
        try:
            if file.is_symlink() or not file.is_file():
                continue
            resolved = file.resolve()
            if not resolved.is_relative_to(root_res):
                continue
            yield resolved
        except Exception:
            continue


def _resolve_confined_category_dir(base_dir: Path, category: str) -> Path:
    """Validate and resolve a vault category subdirectory without allowing traversal outside base_dir."""
    base_res = base_dir.resolve()
    cat_clean = (category or "").strip().replace("\\", "/").strip("/")
    if not cat_clean or ".." in Path(cat_clean).parts or ":" in cat_clean or "\x00" in cat_clean:
        raise ValueError(f"Invalid knowledge category: '{category}'")
    candidate = base_dir / cat_clean
    if candidate.exists() and candidate.is_symlink():
        raise ValueError(f"Symlink category directories are prohibited: '{category}'")
    resolved = candidate.resolve()
    if resolved == base_res or not resolved.is_relative_to(base_res):
        raise ValueError(f"Category '{category}' escapes knowledge directory.")
    return resolved

def parse_frontmatter(content: str) -> Dict[str, Any]:
    """Parse YAML-like frontmatter if present between --- delimiters."""
    meta = {}
    body = content
    if content.startswith("---"):
        parts = content.split("---", 2)
        if len(parts) >= 3:
            raw_meta = parts[1].strip()
            body = parts[2].strip()
            for line in raw_meta.splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    meta[k.strip().lower()] = v.strip()
    return {"meta": meta, "body": body}

def get_knowledge_categories() -> List[str]:
    return ["system", "projects", "research", "sources", "decisions", "journal", "inbox"]

def list_all_notes(category: Optional[str] = None) -> List[Dict[str, Any]]:
    """List all markdown notes across categories or within a specific confined category."""
    base_dir = settings.knowledge_dir.resolve()
    notes = []

    cats = [category] if category else get_knowledge_categories()
    for cat in cats:
        cat_dir = _resolve_confined_category_dir(base_dir, cat)
        if not cat_dir.exists():
            continue
        for file in _iter_vault_markdown(cat_dir, base_resolved=base_dir):
            try:
                stat = file.stat()
                with open(file, "r", encoding="utf-8", errors="replace") as f:
                    content = f.read(500)
                parsed = parse_frontmatter(content)
                title = parsed["meta"].get("title") or file.stem.replace("_", " ").replace("-", " ").title()
                notes.append({
                    "path": file.relative_to(base_dir).as_posix(),
                    "filename": file.name,
                    "title": title,
                    "category": cat,
                    "size_bytes": stat.st_size,
                    "updated_at": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat()
                })
            except Exception:
                pass
    notes.sort(key=lambda x: x["updated_at"], reverse=True)
    return notes

def read_note(rel_path: str) -> Optional[Dict[str, Any]]:
    """Read a markdown note securely, rendering both raw markdown and HTML."""
    base_res = settings.knowledge_dir.resolve()
    raw_clean = (rel_path or "").replace("\\", "/").lstrip("/")
    if not raw_clean or ".." in Path(raw_clean).parts:
        return None
    candidate = settings.knowledge_dir / raw_clean
    if candidate.is_symlink():
        return None
    full_path = candidate.resolve()

    # Boundary check to avoid path traversal and enforce .md files only
    if (
        full_path == base_res
        or not full_path.is_relative_to(base_res)
        or full_path.suffix.lower() != ".md"
        or not full_path.is_file()
    ):
        return None
    safe_path = full_path.relative_to(base_res).as_posix()
        
    try:
        with open(full_path, "r", encoding="utf-8", errors="replace") as f:
            content = f.read()
            
        parsed = parse_frontmatter(content)
        rendered_html = render_markdown_safe(parsed["body"])
        stat = full_path.stat()
        parts = safe_path.split("/", 1)
        category = parts[0] if len(parts) > 1 else "inbox"
        title = parsed["meta"].get("title") or full_path.stem.replace("_", " ").replace("-", " ").title()
        
        return {
            "path": safe_path,
            "filename": full_path.name,
            "category": category,
            "title": title,
            "meta": parsed["meta"],
            "raw_content": content,
            "rendered_html": rendered_html,
            "updated_at": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat()
        }
    except Exception:
        return None

def write_note_atomic(rel_path: str, content: str) -> bool:
    """Safely write a .md note using an atomic rename operation and index it into FTS5."""
    base_res = settings.knowledge_dir.resolve()
    raw_clean = (rel_path or "").replace("\\", "/").lstrip("/")
    if not raw_clean or ".." in Path(raw_clean).parts or "\x00" in raw_clean:
        raise ValueError("Invalid target path outside knowledge repository.")
    candidate = settings.knowledge_dir / raw_clean
    if candidate.exists() and candidate.is_symlink():
        raise ValueError("Refusing to write through symbolic link inside knowledge vault.")
    full_path = candidate.resolve()

    if full_path == base_res or not full_path.is_relative_to(base_res):
        raise ValueError("Invalid target path outside knowledge repository.")
    if full_path.suffix.lower() != ".md":
        raise ValueError("Knowledge vault notes must use the .md extension.")
    safe_path = full_path.relative_to(base_res).as_posix()
        
    full_path.parent.mkdir(parents=True, exist_ok=True)
    
    # Write to temp file in same directory first
    temp_dir = full_path.parent
    with tempfile.NamedTemporaryFile("w", dir=temp_dir, delete=False, encoding="utf-8") as tf:
        tf.write(content)
        temp_name = tf.name
        
    try:
        # On Windows, replace requires destination to be overwritten atomically or removed
        os.replace(temp_name, full_path)
    except Exception as e:
        if os.path.exists(temp_name):
            os.remove(temp_name)
        raise e
        
    # Update search index for this file
    index_single_note(safe_path, content)
    return True

def index_single_note(rel_path: str, content: str):
    """Index or update a single note in SQLite FTS5."""
    parsed = parse_frontmatter(content)
    parts = rel_path.split("/", 1)
    category = parts[0] if len(parts) > 1 else "inbox"
    filename = Path(rel_path).name
    title = parsed["meta"].get("title") or Path(rel_path).stem.replace("_", " ").replace("-", " ").title()
    now = datetime.now(timezone.utc).isoformat()
    
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        # Remove existing entry if any
        cursor.execute("DELETE FROM knowledge_fts WHERE path = ?", (rel_path,))
        # Insert new FTS entry
        cursor.execute("""
        INSERT INTO knowledge_fts (path, title, category, content, updated_at)
        VALUES (?, ?, ?, ?, ?)
        """, (rel_path, title, category, f"{title}\n{parsed['body']}", now))
        conn.commit()
    finally:
        conn.close()

def rebuild_knowledge_index() -> int:
    """Full rebuild of SQLite FTS5 knowledge index."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM knowledge_fts;")
        
        count = 0
        now = datetime.now(timezone.utc).isoformat()
        base_res = settings.knowledge_dir.resolve()
        for cat in get_knowledge_categories():
            cat_dir = base_res / cat
            if not cat_dir.exists() or cat_dir.is_symlink():
                continue
            for file in _iter_vault_markdown(cat_dir, base_resolved=base_res):
                try:
                    rel_path = file.relative_to(base_res).as_posix()
                    with open(file, "r", encoding="utf-8", errors="replace") as f:
                        content = f.read()
                    parsed = parse_frontmatter(content)
                    title = parsed["meta"].get("title") or file.stem.replace("_", " ").replace("-", " ").title()
                    cursor.execute("""
                    INSERT INTO knowledge_fts (path, title, category, content, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    """, (rel_path, title, cat, f"{title}\n{parsed['body']}", now))
                    count += 1
                except Exception:
                    pass
                    
        conn.commit()
    finally:
        conn.close()
    return count

def search_knowledge(query: str, restrict_paths: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    """Search knowledge repository using SQLite FTS5.

    If `restrict_paths` is given, only those vault paths are searched (filtering happens in SQL,
    before the result limit, so scoped searches are not truncated by unrelated notes).
    """
    if not query.strip():
        return []
    if restrict_paths is not None and not restrict_paths:
        return []
        
    # Sanitize FTS5 query terms defensively
    clean_terms = re.findall(r'\w+', query)
    if not clean_terms:
        return []
    fts_query = " ".join([f'"{term}"*' for term in clean_terms])
    scope_sql, scope_args = "", ()
    if restrict_paths is not None:
        scope_sql = f" AND path IN ({','.join('?' * len(restrict_paths))})"
        scope_args = tuple(restrict_paths)
    
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        # Highlight with control-character sentinels, escape the whole snippet, then
        # restore <mark>. The template renders `snippet|safe`, so the snippet must be
        # HTML-safe here: note bodies are untrusted.
        cursor.execute(f"""
        SELECT path, title, category, snippet(knowledge_fts, 3, char(2), char(3), '...', 20) as snippet, updated_at
        FROM knowledge_fts
        WHERE knowledge_fts MATCH ?{scope_sql}
        ORDER BY rank
        LIMIT 30;
        """, (fts_query, *scope_args))
        rows = cursor.fetchall()
        results = []
        for row in rows:
            d = dict(row)
            d["snippet"] = html.escape(d["snippet"] or "").replace("\x02", "<mark>").replace("\x03", "</mark>")
            results.append(d)
    except sqlite3.OperationalError:
        # Fallback to simple LIKE if syntax issue
        like_query = f"%{query.strip()}%"
        cursor.execute(f"""
        SELECT path, title, category, substr(content, 1, 150) as snippet, updated_at
        FROM knowledge_fts
        WHERE (title LIKE ? OR content LIKE ?){scope_sql}
        LIMIT 30;
        """, (like_query, like_query, *scope_args))
        rows = cursor.fetchall()
        results = []
        for row in rows:
            d = dict(row)
            d["snippet"] = html.escape(d["snippet"] or "")
            results.append(d)
    finally:
        conn.close()
        
    return results

def seed_initial_knowledge():
    """Create starter documentation notes in the knowledge folders if empty."""
    welcome_path = "system/welcome.md"
    if not (settings.knowledge_dir / welcome_path).exists():
        content = """---
title: Welcome to Qwen Collective
category: system
created: 2026-10-14
tags: [architecture, intro]
---

# Qwen Collective Knowledge Base

Welcome to the persistent knowledge repository of Qwen Collective.

## Core Principles
1. **Local Ownership**: This directory contains raw Markdown files. It can be opened directly in Obsidian or any plain text editor.
2. **Persistence**: Knowledge stored here survives model upgrades, server reboots, and compute node replacements.
3. **Structured Taxonomy**:
   - `system/`: Operational policies, architecture notes, and hardware maps.
   - `projects/`: Specific research or construction efforts.
   - `research/`: Synthesized findings and source analyses.
   - `sources/`: Transcripts, reference summaries, and bookmarks.
   - `decisions/`: Architecture Decision Records (ADRs).
   - `journal/`: Daily logs and historical operational records.
   - `inbox/`: Staged external findings awaiting review and promotion.
"""
        write_note_atomic(welcome_path, content)
