#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = [
# ]
# ///
import argparse
import html
import http.server
import io
import ipaddress
import json
import os
import re
import urllib.parse
from pathlib import Path

DEFAULT_PORT = 33333
DEFAULT_BIND = "127.0.0.1"
MARKDOWN_EXTENSIONS = {".md", ".markdown"}
HTML_EXTENSIONS = {".html", ".htm"}
TEXT_EXTENSIONS = {
    ".txt", ".log", ".csv", ".tsv", ".json", ".jsonl", ".yaml", ".yml",
    ".toml", ".ini", ".conf", ".cfg", ".env", ".xml", ".sql", ".py",
    ".sh", ".bash", ".zsh", ".js", ".mjs", ".ts", ".jsx", ".tsx", ".css",
}
IMAGE_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".avif": "image/avif",
    ".bmp": "image/bmp",
    ".ico": "image/vnd.microsoft.icon",
}
PREVIEW_EXTENSIONS = MARKDOWN_EXTENSIONS | HTML_EXTENSIONS | TEXT_EXTENSIONS | IMAGE_TYPES.keys()
TEXT_CONTENT_TYPE = "text/plain; charset=utf-8"
TEXT_PREVIEW_LIMIT = 1024 * 1024
NON_TEXT_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")

NAVIGATION_CSS = """
.preview-shell {
  display: flex;
  flex-direction: column;
  height: 100vh;
  height: 100dvh;
  overflow: hidden;
}
.preview-layout { display: flex; flex: 1; min-height: 0; }
.file-nav {
  display: flex;
  flex-direction: column;
  box-sizing: border-box;
  width: 240px;
  flex-shrink: 0;
  padding: 20px 12px;
  border-right: 1px solid GrayText;
}
.file-nav h2 { font-size: 14px; margin: 0 8px 12px; }
.file-nav iframe {
  flex: 1;
  width: 100%;
  min-height: 0;
  border: 0;
}
.preview-pane { flex: 1; min-width: 0; min-height: 0; overflow: auto; overscroll-behavior: contain; }
.inline-preview { border: 0; }
.preview-shell [hidden] { display: none; }
@media (max-width: 600px) {
  .preview-layout { flex-direction: column; }
  .file-nav {
    width: auto;
    height: min(35vh, 220px);
    border-right: 0;
    border-bottom: 1px solid GrayText;
  }
}
"""

DIRECTORY_VIEWER_TEMPLATE = """<!DOCTYPE html>
<html lang="ko">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>파일 탐색</title>
  <style>
    {navigation_css}
    body {{ margin: 0; color-scheme: light dark; font-family: system-ui, sans-serif; }}
    .empty-view {{
      flex: 1;
      align-self: stretch;
      display: grid;
      place-items: center;
      padding: 24px;
      color: GrayText;
      text-align: center;
    }}
  </style>
</head>
<body class="preview-shell">
  <div class="preview-layout">
    {navigation}
    {pane}
  </div>
</body>
</html>
"""

MD_VIEWER_TEMPLATE = """<!DOCTYPE html>
<html lang="ko">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{title} - Markdown Preview</title>
  <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/github-markdown-css@5.9.0/github-markdown.min.css" integrity="sha384-mYBW/AGDT6JhlmN0DlBZPH4430+HhjMvn1xOSmsXnjSDn+zfyMwb3xCym6H5ICgn" crossorigin="anonymous">
  <link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/highlightjs/cdn-release@11.9.0/build/styles/github.min.css" integrity="sha384-eFTL69TLRZTkNfYZOLM+G04821K1qZao/4QLJbet1pP4tcF+fdXq/9CdqAbWRl/L" crossorigin="anonymous" id="hljs-light">
  <link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/highlightjs/cdn-release@11.9.0/build/styles/github-dark.min.css" integrity="sha384-wH75j6z1lH97ZOpMOInqhgKzFkAInZPPSPlZpYKYTOqsaizPvhQZmAtLcPKXpLyH" crossorigin="anonymous" id="hljs-dark" media="(prefers-color-scheme: dark)">
  <script src="https://cdn.jsdelivr.net/npm/marked@12.0.2/marked.min.js" integrity="sha384-/TQbtLCAerC3jgaim+N78RZSDYV7ryeoBCVqTuzRrFec2akfBkHS7ACQ3PQhvMVi" crossorigin="anonymous"></script>
  <script src="https://cdn.jsdelivr.net/npm/marked-highlight@2.2.4/lib/index.umd.min.js" integrity="sha384-dwtONjF3cowPvkC6KHs+5ITqp94YuQV+1jCZ2KtfyqNQ+PDzf9EwbuPH8tcknWo5" crossorigin="anonymous"></script>
  <script src="https://cdn.jsdelivr.net/gh/highlightjs/cdn-release@11.9.0/build/highlight.min.js" integrity="sha384-F/bZzf7p3Joyp5psL90p/p89AZJsndkSoGwRpXcZhleCWhd8SnRuoYo4d0yirjJp" crossorigin="anonymous"></script>
  <script src="https://cdn.jsdelivr.net/npm/mermaid@10.9.8/dist/mermaid.min.js" integrity="sha384-N3QqR/7q+xm3BGX+CBbNI8AUmRRqcsDzToy+0z1NLDI0QmTKW8zvwLvqulJgk3dP" crossorigin="anonymous"></script>
  <script src="https://cdn.jsdelivr.net/npm/dompurify@3.4.15/dist/purify.min.js" integrity="sha384-uUMu9JDY09vBzRf9SPcK2VgUj+W/70J6Soc+Dded5P474ElQ63iv9j5N3DE7Kp3N" crossorigin="anonymous"></script>
  <style>
    :root {{
      color-scheme: light dark;
    }}
    body {{
      margin: 0;
      padding: 0;
      background-color: var(--color-canvas-default, #ffffff);
      color: var(--color-fg-default, #1f2328);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans", Helvetica, Arial, sans-serif;
    }}
    @media (prefers-color-scheme: dark) {{
      body {{
        background-color: #0d1117;
        color: #e6edf3;
      }}
    }}
    .preview-header {{
      flex-shrink: 0;
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      justify-content: space-between;
      align-items: center;
      padding: 10px 24px;
      background-color: rgba(246, 248, 250, 0.85);
      backdrop-filter: blur(8px);
      border-bottom: 1px solid #d0d7de;
      font-size: 14px;
    }}
    @media (prefers-color-scheme: dark) {{
      .preview-header {{
        background-color: rgba(22, 27, 34, 0.85);
        border-bottom: 1px solid #30363d;
      }}
    }}
    .preview-filename {{
      font-weight: 600;
      display: flex;
      align-items: center;
      gap: 8px;
      min-width: 0;
      overflow-wrap: anywhere;
    }}
    .preview-actions {{
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
    }}
    .preview-btn {{
      padding: 5px 12px;
      font-size: 13px;
      font-weight: 500;
      border: 1px solid #d0d7de;
      border-radius: 6px;
      background-color: #f6f8fa;
      color: #24292f;
      text-decoration: none;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      transition: background-color 0.2s, border-color 0.2s;
    }}
    .preview-btn:hover {{
      background-color: #f3f4f6;
    }}
    @media (prefers-color-scheme: dark) {{
      .preview-btn {{
        background-color: #21262d;
        border-color: #363b42;
        color: #c9d1d9;
      }}
      .preview-btn:hover {{
        background-color: #30363d;
      }}
    }}
    {navigation_css}
    .markdown-body {{
      box-sizing: border-box;
      min-width: 0;
      max-width: 1500px;
      margin: 0 auto;
      padding: 32px 24px;
    }}
    .mermaid {{
      display: flex;
      justify-content: center;
      margin: 1.5rem 0;
    }}
  </style>
</head>
<body class="preview-shell">
  <div class="preview-header">
    <div class="preview-filename">
      <span>📄</span>
      <span>{filename}</span>
    </div>
    <div class="preview-actions">
      <button class="preview-btn" id="toggleViewBtn" onclick="toggleView()" disabled>Raw 보기</button>
      <button class="preview-btn" onclick="copyRaw()">복사</button>
      <a class="preview-btn" href="?raw=1">원본(Raw) 링크</a>
    </div>
  </div>
  <div class="preview-layout">
    {navigation}
    <main class="preview-pane" tabindex="0">
      <div class="markdown-body" id="content">
        <pre id="raw-content" style="white-space: pre-wrap; font-family: monospace;">{escaped_content}</pre>
        <div id="rendered-content"></div>
      </div>
    </main>
  </div>
  <script>
    const rawMarkdown = {md_json};
    let isRaw = false;

    function render() {{
      if (!window.marked || !window.DOMPurify) return;

      try {{
        const mh = window.markedHighlight && window.markedHighlight.markedHighlight;
        if (mh && window.hljs) {{
          marked.use(mh({{
            langPrefix: 'hljs language-',
            highlight(code, lang) {{
              if (lang && hljs.getLanguage(lang)) {{
                try {{
                  return hljs.highlight(code, {{ language: lang }}).value;
                }} catch (e) {{}}
              }}
              return hljs.highlightAuto(code).value;
            }}
          }}));
        }}
        marked.setOptions({{ breaks: true, gfm: true }});
        const renderedMarkdown = marked.parse(rawMarkdown);
        document.getElementById('rendered-content').innerHTML = DOMPurify.sanitize(
          renderedMarkdown,
          {{ SANITIZE_NAMED_PROPS: true }}
        );
      }} catch (e) {{
        console.error('Markdown render error:', e);
        return;
      }}

      document.getElementById('raw-content').style.display = 'none';
      document.getElementById('toggleViewBtn').disabled = false;

      if (window.mermaid) {{
        try {{
          mermaid.initialize({{
            startOnLoad: false,
            theme: window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'default'
          }});
          document.querySelectorAll('pre code.language-mermaid').forEach((el) => {{
            const pre = el.parentElement;
            const div = document.createElement('div');
            div.className = 'mermaid';
            div.textContent = el.textContent;
            pre.replaceWith(div);
          }});
          mermaid.run();
        }} catch (e) {{
          console.error('Mermaid render error:', e);
        }}
      }}
    }}

    function toggleView() {{
      const btn = document.getElementById('toggleViewBtn');
      if (btn.disabled) return;

      isRaw = !isRaw;
      const rawEl = document.getElementById('raw-content');
      const renderedEl = document.getElementById('rendered-content');
      if (isRaw) {{
        rawEl.style.display = 'block';
        renderedEl.style.display = 'none';
        btn.textContent = 'Preview 보기';
      }} else {{
        rawEl.style.display = 'none';
        renderedEl.style.display = 'block';
        btn.textContent = 'Raw 보기';
      }}
    }}

    async function copyRaw() {{
      let copied = false;
      try {{
        if (typeof navigator.clipboard?.writeText === 'function') {{
          await navigator.clipboard.writeText(rawMarkdown);
          copied = true;
        }}
      }} catch {{
        // Try the fallback when the Clipboard API fails.
      }}

      if (!copied) {{
        let textarea;
        try {{
          textarea = document.createElement('textarea');
          textarea.value = rawMarkdown;
          document.body.appendChild(textarea);
          textarea.select();
          copied = document.execCommand('copy');
        }} catch {{
          copied = false;
        }} finally {{
          textarea?.remove();
        }}
      }}

      alert(copied
        ? '마크다운 본문이 클립보드에 복사되었습니다.'
        : '마크다운 본문을 클립보드에 복사하지 못했습니다.');
    }}

    render();
  </script>
</body>
</html>
"""


def directory_url(directory, root):
    relative = directory.relative_to(root)
    if relative == Path("."):
        return "/"
    return "/" + urllib.parse.quote_from_bytes(os.fsencode(relative.as_posix())) + "/"


def escaped_filename(name):
    return html.escape(os.fsencode(name).decode("utf-8", errors="replace"))


def preview_suffix(path):
    suffix = path.suffix.lower()
    if path.name.startswith(".") and suffix not in PREVIEW_EXTENSIONS:
        return ""
    return suffix


def restricted_path(path, root, allow_dotfiles):
    return any(
        not allow_dotfiles if part.startswith(".") else part.lower().endswith(".env")
        for part in path.relative_to(root).parts
    )


def resolve_served_path(path, root, allow_hidden=False, *, allow_dotfiles=False):
    resolved = path.resolve(strict=True)
    resolved.relative_to(root)
    if not allow_hidden and (
        restricted_path(path, root, allow_dotfiles)
        or restricted_path(resolved, root, allow_dotfiles)
    ):
        raise PermissionError("Hidden path")
    return resolved


class UTF8RequestHandler(http.server.SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def __init__(self, *args, allow_hidden=False, allow_dotfiles=False, allowed_ips=None, **kwargs):
        self.allow_hidden = allow_hidden
        self.allow_dotfiles = allow_dotfiles
        self.allowed_ips = allowed_ips
        super().__init__(*args, **kwargs)

    def parse_request(self):
        if not super().parse_request():
            return False
        if self.allowed_ips:
            client_ip = ipaddress.ip_address(self.client_address[0])
            if not client_ip.is_loopback and client_ip not in self.allowed_ips:
                self.send_error(http.HTTPStatus.FORBIDDEN, "Client IP is not allowed")
                return False
        return True

    def guess_type(self, path):
        # .md 파일은 raw 요청 시 브라우저에서 다운로드되지 않고 텍스트로 바로 보이도록 text/plain 지정
        suffix = Path(path).suffix.lower()
        if suffix in MARKDOWN_EXTENSIONS:
            return TEXT_CONTENT_TYPE

        if suffix in IMAGE_TYPES and urllib.parse.urlsplit(self.path).query == "__preview_html=content":
            return IMAGE_TYPES[suffix]

        ctype = super().guess_type(path)
        # text 타입인데 charset이 지정되지 않은 경우 utf-8 추가
        if ctype and ctype.startswith("text/") and "charset" not in ctype:
            ctype += "; charset=utf-8"
        return ctype

    def navigation_panel(self, directory, current=""):
        url = directory_url(directory, Path(self.directory).resolve())
        query = {"listing": "1"}
        if current:
            query["current"] = current
        src = html.escape(f"{url}?{urllib.parse.urlencode(query, errors='surrogateescape')}")
        return (
            '<nav class="file-nav" aria-label="파일 목록"><h2>파일 목록</h2>'
            f'<iframe title="파일 목록" src="{src}"></iframe></nav>'
        )

    def list_directory(self, path, current=""):
        pane = '<main class="empty-view">파일 목록에서 파일을 선택하세요.</main>'
        if current:
            pane = (
                '<iframe class="preview-pane inline-preview" sandbox="allow-same-origin" '
                f'title="{escaped_filename(current)}" src="?__preview_html=content"></iframe>'
            )
        return self.send_html(DIRECTORY_VIEWER_TEMPLATE.format(
            navigation_css=NAVIGATION_CSS,
            navigation=self.navigation_panel(path, current),
            pane=pane,
        ))

    def send_head(self):
        # 쿼리 파라미터 확인 (?raw=1 여부)
        parsed_url = urllib.parse.urlsplit(self.path)
        query_params = urllib.parse.parse_qs(parsed_url.query, errors="surrogateescape")
        is_raw = "raw" in query_params and query_params["raw"][0] in ("1", "true", "yes")

        try:
            # translate_path는 surrogatepass로 디코딩하므로 파일명 바이트를 보존해 전달한다.
            decoded = os.fsdecode(urllib.parse.unquote_to_bytes(parsed_url.path))
            translated = self.translate_path(urllib.parse.quote(decoded, errors="surrogatepass"))
            requested_path = Path(translated)
            serve_root = Path(self.directory).resolve(strict=True)
            path = resolve_served_path(
                requested_path, serve_root, self.allow_hidden, allow_dotfiles=self.allow_dotfiles
            )
        except (FileNotFoundError, NotADirectoryError):
            self.send_error(http.HTTPStatus.NOT_FOUND, "File not found")
            return None
        except (OSError, RuntimeError, ValueError):
            self.send_error(http.HTTPStatus.FORBIDDEN, "Path is outside the serving root")
            return None

        if query_params.get("listing") == ["1"] and path.is_dir():
            return self.render_navigation(path, query_params.get("current", [""])[0])

        suffix = preview_suffix(requested_path)
        if parsed_url.query == "__preview_html=view" and path.is_file():
            if not suffix or suffix in TEXT_EXTENSIONS or suffix in IMAGE_TYPES:
                return self.list_directory(requested_path.parent, requested_path.name)

        if parsed_url.query == "__preview_html=content":
            if not path.is_file():
                self.send_error(http.HTTPStatus.NOT_FOUND, "File not found")
                return None
            if not suffix or suffix in TEXT_EXTENSIONS:
                return self.preview_text(path, extensionless=not suffix)
            if suffix not in PREVIEW_EXTENSIONS:
                self.send_error(http.HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "No preview for this file type")
                return None

        if not is_raw and suffix in MARKDOWN_EXTENSIONS and path.is_file():
            return self.preview_text(path, markdown=True)

        if path.is_dir():
            if not parsed_url.path.endswith(("/", "%2f", "%2F")):
                location = parsed_url._replace(path=parsed_url.path + "/").geturl()
                self.send_response(http.HTTPStatus.MOVED_PERMANENTLY)
                self.send_header("Location", location)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return None

            if query_params.get("nav") == ["1"]:
                return self.list_directory(path)

            for name in ("index.html", "index.htm"):
                try:
                    index = resolve_served_path(
                        path / name, serve_root, self.allow_hidden, allow_dotfiles=self.allow_dotfiles
                    )
                except FileNotFoundError:
                    continue
                except (OSError, RuntimeError, ValueError):
                    self.send_error(http.HTTPStatus.FORBIDDEN, "Path is outside the serving root")
                    return None
                if index.is_file():
                    return self.send_static_file(index, name)
            return self.list_directory(path)

        if translated.endswith("/") or not path.is_file():
            self.send_error(http.HTTPStatus.NOT_FOUND, "File not found")
            return None
        return self.send_static_file(path, requested_path)

    def send_file_headers(self, content_type, size, stat):
        # HTTP 날짜의 초 단위 정밀도로는 같은 초의 수정을 구분할 수 없다.
        tag = f'"{stat.st_dev:x}-{stat.st_ino:x}-{stat.st_size:x}-{stat.st_mtime_ns:x}-{stat.st_ctime_ns:x}"'
        etag = "W/" + tag
        condition = ",".join(self.headers.get_all("If-None-Match", []))
        unchanged = condition.strip() == "*" or any(
            candidate.strip() in (tag, etag) for candidate in condition.split(",")
        )
        self.send_response(http.HTTPStatus.NOT_MODIFIED if unchanged else http.HTTPStatus.OK)
        self.send_header("Cache-Control", "no-cache")
        self.send_header("ETag", etag)
        self.send_header("Last-Modified", self.date_time_string(stat.st_mtime))
        if not unchanged:
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(size))
        self.end_headers()
        return not unchanged

    def send_static_file(self, path, display_path):
        # 표준 핸들러가 경로를 다시 선택하지 않도록 검사한 경로를 직접 연다.
        try:
            file = path.open("rb")
        except OSError:
            self.send_error(http.HTTPStatus.NOT_FOUND, "File not found")
            return None

        try:
            stat = os.fstat(file.fileno())
            if not self.send_file_headers(self.guess_type(display_path), stat.st_size, stat):
                file.close()
                return None
            return file
        except BaseException:
            file.close()
            raise

    def render_navigation(self, directory, current):
        root = Path(self.directory).resolve()
        try:
            entries = sorted(directory.iterdir(), key=lambda entry: (not entry.is_dir(), entry.name.lower()))
        except OSError:
            self.send_error(http.HTTPStatus.NOT_FOUND, "No permission to list directory")
            return None

        base = directory_url(directory, root)
        rows = ['<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8">',
                """<style>
                html { overscroll-behavior: contain; }
                body { margin: 0; font: 14px system-ui, sans-serif; color-scheme: light dark; }
                a, .unsupported {
                  display: block;
                  padding: 6px 8px;
                  border-radius: 6px;
                  overflow-wrap: anywhere;
                }
                a { color: inherit; text-decoration: none; }
                a:hover, a[aria-current] { background: rgba(127, 127, 127, .18); }
                a[aria-current] { font-weight: 600; }
                .unsupported { color: GrayText; }
                </style></head><body>"""]
        if directory != root:
            parent = directory_url(directory.parent, root)
            parent += "?listing=1"
            rows.append(f'<a href="{html.escape(parent, quote=True)}">📁 상위 폴더</a>')
        for entry in entries:
            try:
                resolve_served_path(entry, root, self.allow_hidden, allow_dotfiles=self.allow_dotfiles)
                is_dir = entry.is_dir()
                if not is_dir and not entry.is_file():
                    continue
            except (OSError, RuntimeError, ValueError):
                continue
            suffix = preview_suffix(entry)
            if not is_dir and suffix and suffix not in PREVIEW_EXTENSIONS:
                name = escaped_filename(entry.name)
                rows.append(f'<span class="unsupported" title="미리보기 미지원">📄 {name}</span>')
                continue
            url = base + urllib.parse.quote_from_bytes(os.fsencode(entry.name), safe="")
            inline_preview = not is_dir and suffix not in MARKDOWN_EXTENSIONS | HTML_EXTENSIONS
            if is_dir:
                url += "/?listing=1"
            elif inline_preview:
                url += "?__preview_html=view"
            target = "" if is_dir else ' target="_top"'
            selected = ' aria-current="page"' if not is_dir and entry.name == current else ""
            icon = "📁" if is_dir else "📄"
            rows.append(
                f'<a href="{html.escape(url, quote=True)}"{target}{selected}>'
                f'{icon} {escaped_filename(entry.name)}</a>'
            )
        if current:
            rows.append("""<script>
                document.querySelector('[aria-current]')?.scrollIntoView({block: 'nearest'});
            </script>""")
        rows.append("</body></html>")
        return self.send_html("\n".join(rows))

    def preview_text(self, path, *, extensionless=False, markdown=False):
        try:
            with path.open("rb") as file:
                # Skip large files before reading, and cap reads if a file grows.
                data = b""
                stat = os.fstat(file.fileno())
                too_large = stat.st_size > TEXT_PREVIEW_LIMIT
                if not too_large:
                    data = file.read(TEXT_PREVIEW_LIMIT + 1)
        except OSError:
            self.send_error(http.HTTPStatus.NOT_FOUND, "File not found")
            return None

        if too_large or len(data) > TEXT_PREVIEW_LIMIT:
            self.send_error(http.HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "Text preview limit is 1 MiB")
            return None

        if markdown:
            content = data.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
            return self.render_markdown(path, content)
        if extensionless:
            try:
                content = data.decode("utf-8-sig")
            except UnicodeDecodeError:
                content = None
            if content is None or NON_TEXT_CHARS.search(content):
                self.send_error(http.HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "File is not UTF-8 text")
                return None

        if not self.send_file_headers(TEXT_CONTENT_TYPE, len(data), stat):
            return None
        return io.BytesIO(data)

    def render_markdown(self, file_path, content):
        filename = Path(file_path).name
        # 스크립트 태그 탈출 방지
        safe_json = json.dumps(content).replace("</", "<\\/")
        return self.send_html(MD_VIEWER_TEMPLATE.format(
            title=escaped_filename(filename),
            filename=escaped_filename(filename),
            escaped_content=html.escape(content),
            md_json=safe_json,
            navigation_css=NAVIGATION_CSS,
            navigation=self.navigation_panel(file_path.parent, filename),
        ))

    def send_html(self, page):
        return self.send_buffer(page.encode("utf-8", "surrogateescape"), "text/html; charset=utf-8")

    def send_buffer(self, data, content_type):
        self.send_response(http.HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()

        return io.BytesIO(data)


def run():
    parser = argparse.ArgumentParser(
        description="UTF-8 지원 HTTP 서버 (Safari/Chrome 한글 깨짐 방지)"
    )
    parser.add_argument(
        "directory",
        nargs="?",
        default=None,
        help="서빙할 루트 디렉터리 (기본값: 현재 디렉터리)",
    )
    parser.add_argument(
        "-p",
        "--port",
        type=int,
        default=DEFAULT_PORT,
        help=f"서버 포트 (기본값: {DEFAULT_PORT})",
    )
    parser.add_argument(
        "-b",
        "--bind",
        type=str,
        default=DEFAULT_BIND,
        help=f"바인딩 주소 (기본값: {DEFAULT_BIND})",
    )
    parser.add_argument(
        "--allow-hidden",
        action="store_true",
        help="모든 바인딩에서 숨김 파일·디렉터리와 .env 확장자 파일을 제공 (로컬 바인딩은 점으로 시작하는 이름만 기본 허용)",
    )
    access_group = parser.add_mutually_exclusive_group()
    access_group.add_argument(
        "--public",
        action="store_true",
        default=False,
        help="모든 네트워크 인터페이스에서 접근 허용 (0.0.0.0 바인딩)",
    )
    access_group.add_argument(
        "--allow-ip",
        type=ipaddress.IPv4Address,
        action="append",
        default=None,
        metavar="IP",
        help="지정한 클라이언트 IPv4와 localhost만 허용 (반복 지정 가능, 0.0.0.0 바인딩)",
    )
    args = parser.parse_args()

    requested_dir = Path(args.directory or ".")
    try:
        serve_dir = requested_dir.expanduser().resolve(strict=True)
    except (OSError, RuntimeError):
        parser.error(f"서빙 경로가 존재하지 않거나 접근할 수 없습니다: {requested_dir}")
    if not serve_dir.is_dir():
        parser.error(f"서빙 경로가 디렉터리가 아닙니다: {serve_dir}")
    bind_addr = "0.0.0.0" if args.public or args.allow_ip else args.bind
    allowed_ips = set(args.allow_ip) if args.allow_ip else None

    def handler_factory(*h_args, **h_kwargs):
        return UTF8RequestHandler(
            *h_args, directory=str(serve_dir), allowed_ips=allowed_ips,
            allow_hidden=args.allow_hidden, allow_dotfiles=allow_dotfiles, **h_kwargs
        )

    http.server.ThreadingHTTPServer.allow_reuse_address = True

    with http.server.ThreadingHTTPServer((bind_addr, args.port), handler_factory) as httpd:
        allow_dotfiles = ipaddress.ip_address(httpd.server_address[0]).is_loopback
        print(f" Serving HTTP on {bind_addr} port {args.port} ...")
        print(f" Root directory : {serve_dir}")
        if allowed_ips:
            print(f" Allowed clients: localhost, {', '.join(map(str, args.allow_ip))}")
        print(" Press Ctrl+C to stop.")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n Keyboard interrupt received, exiting.")


if __name__ == "__main__":
    run()
