import itertools
import os
import re
import fnmatch
from pathlib import Path
from typing import Any

import sys

if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).parent.resolve()
else:
    BASE_DIR = Path(__file__).parent.parent.resolve()

CONFIG_FILE = BASE_DIR / "config.json"

CRITICAL_BLOCKED_WRITE_ROOTS = [
    r"C:\Windows",
    r"C:\Program Files",
    r"C:\Program Files (x86)",
    r"C:\ProgramData",
] if os.name == 'nt' else [
    "/bin", "/sbin", "/usr/bin", "/usr/sbin", "/etc", "/root"
]

PROTECTED_SENSITIVE_DIRS = [
    ".ssh", ".aws", ".azure", ".kube", ".gnupg", "startup"
]

# Files that routinely hold credentials or tokens. Read access is blocked by default
# (config: server.protect_secret_files, default true) so a remote MCP client cannot
# exfiltrate them. Template files (*.example / *.sample / *.template) stay readable.
SECRET_FILE_PATTERNS = [
    ".env", ".env.*", "*.env",
    "credentials.json", "gdrive_token.json", "service_account.json", "storage_state.json",
    "*.token.json", "oauth.db",
    "id_rsa", "id_ed25519", "id_ecdsa", "*.ppk", "*.pfx", "*.p12",
]
SECRET_TEMPLATE_SUFFIXES = (".example", ".sample", ".template")
SECRET_PROJECT_FILES = ("config.json", "hosts.json")


def _secret_protection_enabled() -> bool:
    """Return True unless the operator explicitly disabled server.protect_secret_files (fails closed)."""
    try:
        from config import load_config
        return bool(load_config().get("server", {}).get("protect_secret_files", True))
    except Exception:
        return True


def is_secret_file(path: "str | Path") -> bool:
    """Heuristically detect credential/token files by name (and Defroster's own config files by location)."""
    raw_name = Path(path).name
    # Strip NTFS alternate data streams (e.g. config.json::$DATA) and Windows trailing dots/spaces
    name = raw_name.split(":", 1)[0].rstrip(" .").casefold()
    if name.endswith(SECRET_TEMPLATE_SUFFIXES):
        return False
    if any(fnmatch.fnmatch(name, pat) for pat in SECRET_FILE_PATTERNS):
        return True
    if name in SECRET_PROJECT_FILES:
        try:
            return Path(path).resolve().parent == BASE_DIR.resolve()
        except Exception:
            return False
    return False


def _get_sandbox_config():
    """Load workspace sandbox settings (cached load_config; same root resolution as the shell module)."""
    try:
        from config import load_config
        from modules.shell_processes import resolve_workspace_root
        server_cfg = load_config().get("server", {})
        enforce_sandbox = server_cfg.get("enforce_workspace_sandbox", True)
        return enforce_sandbox, Path(resolve_workspace_root())
    except Exception:
        # Fail closed: sandbox stays enforced on the default workspace
        return True, (BASE_DIR / "workspace").resolve()


def _is_binary_file(file_path: Path) -> bool:
    """Check if file contains null bytes (binary file)."""
    try:
        with open(file_path, "rb") as f:
            chunk = f.read(1024)
            return b"\x00" in chunk
    except Exception:
        return True


def _clean_path_input(raw_path_str: str) -> str:
    """Safely sanitize raw path input from LLMs / MCP clients without truncating or mangling valid path components.
    
    Strips accidental wrapping quotes, stray internal quotes, and unescapes double backslashes.
    """
    if not raw_path_str:
        return ""
    clean = str(raw_path_str).strip()
    # Strip wrapping single/double quotes (e.g. '"src/main.py"' -> 'src/main.py')
    if (clean.startswith('"') and clean.endswith('"')) or (clean.startswith("'") and clean.endswith("'")):
        clean = clean[1:-1].strip()
    # Remove internal double quotes (strictly prohibited by Windows filesystem)
    clean = clean.replace('"', '')
    # Normalize escaped double backslashes if passed from JSON-RPC
    if clean.startswith("\\\\"):
        clean = "\\\\" + clean[2:].replace("\\\\", "\\")
    else:
        clean = clean.replace("\\\\", "\\")
    return clean.strip()


def _normalize_and_resolve_path(raw_path_str: str) -> str:
    """Normalize UNC, DOS 8.3, symlinks, junctions, and relative segments into a canonical path."""
    if "\0" in raw_path_str:
        raise ValueError("Invalid path: null byte detected.")

    clean_str = _clean_path_input(raw_path_str)

    # Strip UNC device namespace prefixes (\\?\UNC\server\share -> \\server\share, \\?\C:\ -> C:\, \\.\C:\ -> C:\)
    if clean_str.startswith("\\\\?\\UNC\\") or clean_str.startswith("\\\\?\\unc\\"):
        clean_str = "\\\\" + clean_str[8:]
    elif clean_str.startswith("\\\\?\\") or clean_str.startswith("\\\\.\\") or clean_str.startswith("//?/"):
        clean_str = clean_str[4:]

    # Resolve 8.3 short names and symlinks on Windows
    if os.name == 'nt':
        try:
            import ctypes
            buf = ctypes.create_unicode_buffer(32768)
            res = ctypes.windll.kernel32.GetLongPathNameW(clean_str, buf, 32768)
            if res > 0:
                clean_str = buf.value
            else:
                parent = os.path.dirname(clean_str)
                fname = os.path.basename(clean_str)
                if parent and ctypes.windll.kernel32.GetLongPathNameW(parent, buf, 32768) > 0:
                    clean_str = os.path.join(buf.value, fname)
        except Exception:
            pass

    resolved = os.path.abspath(os.path.realpath(clean_str))
    return resolved


def _validate_path(target_path_str: str, for_write: bool = False) -> Path:
    """Validate and sandbox path against path traversal attacks, UNC bypasses, and unauthorized system writes."""
    if "\0" in target_path_str:
        raise ValueError("Invalid path: null byte detected.")

    clean_target = _clean_path_input(target_path_str)
    if not clean_target:
        raise ValueError("Target path cannot be empty.")

    enforce_sandbox, ws_root = _get_sandbox_config()
    ws_root_resolved = Path(os.path.realpath(os.path.abspath(str(ws_root))))

    # Check for workspace alias prefix (workspace:/..., workspace:\..., workspace:..., @workspace/..., @workspace\...)
    alias_prefix = None
    clean_lower = clean_target.lower()
    for pfx in ("workspace:/", "workspace:\\", "workspace:", "@workspace/", "@workspace\\", "@workspace"):
        if clean_lower.startswith(pfx):
            alias_prefix = pfx
            break

    if alias_prefix:
        rel_part = clean_target[len(alias_prefix):].lstrip("/\\")
        combined = os.path.join(str(ws_root_resolved), rel_part)
        canonical_path = _normalize_and_resolve_path(combined)
    else:
        # Check if clean_target is an absolute path with drive letter or UNC
        is_absolute_drive = len(clean_target) >= 2 and clean_target[1] == ':' and clean_target[0].isalpha()
        is_unc = clean_target.startswith("\\\\") or clean_target.startswith("//")

        if is_absolute_drive or is_unc:
            # Full absolute path provided
            canonical_path = _normalize_and_resolve_path(clean_target)
        else:
            # Relative path (e.g. "src/file.py", "./notes.txt", "/script.py", "\test.py")
            # Strip leading slashes to prevent Path("/foo") from jumping to drive root
            rel_clean = clean_target.lstrip("/\\")
            combined = os.path.join(str(ws_root_resolved), rel_clean)
            canonical_path = _normalize_and_resolve_path(combined)

    canonical_cf = canonical_path.casefold()

    if enforce_sandbox:
        ws_canonical = _normalize_and_resolve_path(str(ws_root_resolved))
        ws_cf = ws_canonical.casefold()
        sep = os.sep.casefold()

        is_inside = (canonical_cf == ws_cf) or canonical_cf.startswith(ws_cf + sep) or canonical_cf.startswith(ws_cf + "/")
        if not is_inside:
            raise PermissionError(
                f"Sandbox Violation: Path '{target_path_str}' is outside allowed workspace '{ws_canonical}'. "
                f"Tip: Target files inside workspace root, use relative paths or 'workspace:/<path>', or use 'directory_list' to discover available files."
            )

    # Hard write guards (evaluated regardless of sandbox settings)
    if for_write:
        # Check system write roots with casefolded comparison
        for root in CRITICAL_BLOCKED_WRITE_ROOTS:
            root_canonical = _normalize_and_resolve_path(root)
            root_cf = root_canonical.casefold()
            sep = os.sep.casefold()
            if canonical_cf == root_cf or canonical_cf.startswith(root_cf + sep) or canonical_cf.startswith(root_cf + "/"):
                raise PermissionError(f"Security Shield: Direct write access to system directory '{root}' is strictly prohibited.")

        # Check sensitive user/credential directories (.ssh, .aws, .azure, .kube, .gnupg, startup)
        path_parts = [p.casefold() for p in Path(canonical_path).parts]
        for sensitive in PROTECTED_SENSITIVE_DIRS:
            if sensitive in path_parts:
                raise PermissionError(f"Security Shield: Write access to sensitive security credential directory '{sensitive}' is strictly prohibited.")

    return Path(canonical_path)


def file_read(
    file_path: str | None = None,
    start_line: int | None = None,
    end_line: int | None = None,
    max_chars: int = 50000,
    path: str | None = None
) -> str:
    """Read a text file with optional line slicing within allowed workspace boundaries.
    Defroster tool hub: use defroster_catalog() to discover and activate specialized capabilities.

    Args:
        file_path: Relative or absolute path to the target text file.
        start_line: Optional 1-based start line number to begin reading from.
        end_line: Optional 1-based end line number to stop reading at.
        max_chars: Maximum characters to return before truncation (default 50000).
        path: Alias for file_path.
    """
    target = file_path if file_path is not None else (path if path is not None else "")
    if not target:
        return "Error: file_path (or path) parameter is required."

    try:
        validated_path = _validate_path(target, for_write=False)
    except Exception as e:
        return f"Security/Validation Error: {e}"

    if not validated_path.exists():
        return f"Error: File not found: {target}"
    if not validated_path.is_file():
        return f"Error: Path is not a file: {target}"
    if _secret_protection_enabled() and is_secret_file(validated_path):
        return (
            f"Security Shield: Reading '{validated_path.name}' is blocked because it looks like a credential/secret file. "
            "Set server.protect_secret_files=false in config.json to allow this."
        )
        
    try:
        max_chars = max(1, int(max_chars))
        # Stream instead of loading the whole file: only the requested lines / first max_chars are read
        with open(validated_path, encoding="utf-8", errors="replace") as fh:
            if start_line is not None or end_line is not None:
                s = max(0, (start_line - 1) if start_line else 0)
                e = end_line if end_line else None
                content = "\n".join(line.rstrip("\r\n") for line in itertools.islice(fh, s, e))
            else:
                content = fh.read(max_chars + 1)

        if len(content) > max_chars:
            total_bytes = validated_path.stat().st_size
            return content[:max_chars] + f"\n\n[... Truncated after {max_chars} characters, file size is {total_bytes} bytes ...]"
        return content
    except Exception as e:
        return f"Error reading file: {e}"


def file_write(
    file_path: str | None = None,
    content: str = "",
    overwrite: bool = True,
    path: str | None = None
) -> str:
    """Write or overwrite a file on disk within allowed workspace boundaries.
    
    Args:
        file_path: Target path of the file to create or overwrite.
        content: Text content to write.
        overwrite: Allow overwriting existing files (default True).
        path: Alias for file_path.
    """
    target = file_path if file_path is not None else (path if path is not None else "")
    if not target:
        return "Error: file_path (or path) parameter is required."

    try:
        validated_path = _validate_path(target, for_write=True)
    except Exception as e:
        return f"Security/Validation Error: {e}"

    if validated_path.exists() and not overwrite:
        return f"Error: File already exists: {target}"
        
    try:
        validated_path.parent.mkdir(parents=True, exist_ok=True)
        with open(validated_path, "w", encoding="utf-8", newline="") as f:
            f.write(content)
        return f"Successfully wrote {len(content)} characters to {validated_path.name}"
    except Exception as e:
        return f"Error writing file: {e}"


def file_replace_chunk(
    file_path: str | None = None,
    target_chunk: str = "",
    replacement_chunk: str = "",
    path: str | None = None
) -> str:
    """Replace an exact block of text/code in a file.
    
    Args:
        file_path: Path to the target file.
        target_chunk: Exact string block to find and replace.
        replacement_chunk: New replacement string block.
        path: Alias for file_path.
    """
    target = file_path if file_path is not None else (path if path is not None else "")
    if not target:
        return "Error: file_path (or path) parameter is required."

    try:
        validated_path = _validate_path(target, for_write=True)
    except Exception as e:
        return f"Security/Validation Error: {e}"

    if not validated_path.exists() or not validated_path.is_file():
        return f"Error: File not found: {target}"
        
    try:
        content = validated_path.read_text(encoding="utf-8", errors="replace")
        if target_chunk not in content:
            return f"Error: target_chunk was not found in {target}."
        if content.count(target_chunk) > 1:
            return f"Error: target_chunk appears {content.count(target_chunk)} times. Specify a larger unique block."
            
        new_content = content.replace(target_chunk, replacement_chunk, 1)
        with open(validated_path, "w", encoding="utf-8", newline="") as f:
            f.write(new_content)
        return f"Successfully replaced chunk in {target}"
    except Exception as e:
        return f"Error modifying file: {e}"


def file_search_text(
    directory_path: str | None = None,
    search_query: str | None = None,
    file_pattern: str = "*",
    is_regex: bool = False,
    max_matches: int = 50,
    path: str | None = None,
    query: str | None = None
) -> list[dict[str, Any]]:
    """Search for text inside files in a directory (like grep/ripgrep).
    
    Args:
        directory_path: Directory path to search within.
        search_query: Search string or regex pattern to match within file lines.
        file_pattern: Filename glob pattern to restrict search (e.g. '*.py', '*.json').
        is_regex: Treat search_query as regular expression if True.
        max_matches: Maximum total matching lines to return (default 50).
        path: Alias for directory_path.
        query: Alias for search_query.
    """
    raw_dir = directory_path if directory_path is not None else (path if path is not None else ".")
    raw_query = search_query if search_query is not None else (query if query is not None else "")
    if not raw_query:
        return [{"error": "search_query (or query) parameter is required."}]
    try:
        validated_dir = _validate_path(raw_dir, for_write=False)
    except Exception as e:
        return [{"error": f"Security/Validation Error: {e}"}]

    if not validated_dir.exists() or not validated_dir.is_dir():
        return [{"error": f"Invalid directory: {raw_dir}"}]
        
    results = []
    compiled_re = None
    protect_secrets = _secret_protection_enabled()
    if is_regex:
        try:
            compiled_re = re.compile(raw_query, re.IGNORECASE)
        except re.error as e:
            return [{"error": f"Invalid regex: {e}"}]
            
    try:
        for root, _, files in os.walk(str(validated_dir)):
            for f in files:
                if not fnmatch.fnmatch(f, file_pattern):
                    continue
                fp = Path(root) / f
                if protect_secrets and is_secret_file(fp):
                    continue
                if _is_binary_file(fp):
                    continue
                try:
                    with open(fp, encoding="utf-8", errors="ignore") as file_handle:
                        for line_num, line in enumerate(file_handle, 1):
                            matched = False
                            if is_regex and compiled_re:
                                if compiled_re.search(line):
                                    matched = True
                            elif raw_query.lower() in line.lower():
                                matched = True
                                
                            if matched:
                                results.append({
                                    "file": str(fp),
                                    "line": line_num,
                                    "content": line.strip()[:200]
                                })
                                if len(results) >= max_matches:
                                    # v0.9.6: the cut is visible (it used to stop silently at the limit)
                                    results.append({
                                        "truncated": True,
                                        "max_matches": max_matches,
                                        "hint": "Match limit reached; raise max_matches or narrow directory_path/file_pattern.",
                                    })
                                    return results
                except Exception:
                    continue
    except Exception as e:
        return [{"error": str(e)}]
        
    return results


def directory_list(
    directory_path: str | None = None,
    recursive: bool = False,
    max_depth: int = 3,
    path: str | None = None,
    max_entries: int = 500
) -> list[dict[str, Any]] | dict[str, Any]:
    """List files/folders in a directory or render a nested directory tree when recursive=True.

    Args:
        directory_path: Path to the directory (defaults to "." for workspace root).
        recursive: If True, return a nested directory tree up to max_depth.
        max_depth: Maximum recursion depth when recursive=True (default 3).
        path: Alias for directory_path.
        max_entries: Maximum entries returned for a flat listing (default 500); a truncation marker is appended when exceeded.
    """
    if recursive:
        return directory_tree(directory_path=directory_path, max_depth=max_depth, path=path)
    raw_path = directory_path if directory_path is not None else (path if path is not None else ".")
    try:
        validated_dir = _validate_path(raw_path, for_write=False)
    except Exception as e:
        return [{"error": f"Security/Validation Error: {e}"}]

    if not validated_dir.exists() or not validated_dir.is_dir():
        return [{"error": f"Directory not found: {raw_path}"}]
        
    entries = []
    try:
        limit = max(1, int(max_entries))
        items = sorted(validated_dir.iterdir())
        for item in items[:limit]:
            try:
                is_dir = item.is_dir()
                size = item.stat().st_size if item.is_file() else None
            except OSError:
                is_dir, size = False, None
            entries.append({"name": item.name, "is_dir": is_dir, "size_bytes": size, "path": str(item)})
        if len(items) > limit:
            entries.append({
                "truncated": True,
                "shown": limit,
                "total_entries": len(items),
                "hint": "Increase max_entries or narrow directory_path to see the rest.",
            })
    except Exception as e:
        return [{"error": str(e)}]
    return entries


def directory_tree(
    directory_path: str | None = None,
    max_depth: int = 3,
    path: str | None = None
) -> dict[str, Any]:
    """Generate a nested directory hierarchy tree up to max_depth.
    
    Args:
        directory_path: Path to root directory to inspect (defaults to ".").
        max_depth: Maximum recursion depth for tree traversal (default 3).
        path: Alias for directory_path.
    """
    raw_path = directory_path if directory_path is not None else (path if path is not None else ".")
    try:
        validated_dir = _validate_path(raw_path, for_write=False)
    except Exception as e:
        return {"error": f"Security/Validation Error: {e}"}

    def build_tree(current_path: Path, depth: int) -> dict[str, Any]:
        if depth > max_depth:
            return {"name": current_path.name, "type": "directory", "children": "[Depth Limit Reached]"}
            
        tree = {"name": current_path.name, "type": "directory", "children": []}
        try:
            for item in sorted(current_path.iterdir()):
                if item.name in [".git", "__pycache__", "node_modules", ".venv"]:
                    continue
                if item.is_dir():
                    tree["children"].append(build_tree(item, depth + 1))
                else:
                    tree["children"].append({"name": item.name, "type": "file", "size_bytes": item.stat().st_size})
        except Exception:
            pass
        return tree

    return build_tree(validated_dir, 1)


def file_read_clean(file_path: str, start_line: int | None = None, end_line: int | None = None, max_chars: int = 50000) -> str:
    """Read a text file inside the workspace sandbox with optional 1-based line slicing."""
    return file_read(file_path=file_path, start_line=start_line, end_line=end_line, max_chars=max_chars)


def file_write_clean(file_path: str, content: str = "", overwrite: bool = True) -> str:
    """Write or overwrite a file inside the workspace sandbox."""
    return file_write(file_path=file_path, content=content, overwrite=overwrite)


def file_replace_chunk_clean(file_path: str, target_chunk: str, replacement_chunk: str) -> str:
    """Replace a unique exact text block in a workspace file."""
    return file_replace_chunk(file_path=file_path, target_chunk=target_chunk, replacement_chunk=replacement_chunk)


def file_search_text_clean(
    directory_path: str = ".",
    search_query: str = "",
    file_pattern: str = "*",
    is_regex: bool = False,
    max_matches: int = 50
) -> list[dict[str, Any]]:
    """Search for text or regex patterns across workspace files (live grep)."""
    return file_search_text(
        directory_path=directory_path,
        search_query=search_query,
        file_pattern=file_pattern,
        is_regex=is_regex,
        max_matches=max_matches,
    )


def directory_list_clean(directory_path: str = ".", recursive: bool = False, max_depth: int = 3, max_entries: int = 500) -> list[dict[str, Any]] | dict[str, Any]:
    """List files/folders in a workspace directory or render a nested directory tree (recursive=True)."""
    return directory_list(directory_path=directory_path, recursive=recursive, max_depth=max_depth, max_entries=max_entries)
