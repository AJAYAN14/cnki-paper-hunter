#!/usr/bin/env python3
"""
Download CNKI PDF(s) in the background via an external desktop Chrome CDP session
with exact title matching, accurate (non-false-positive) captcha detection,
strict Playwright `download` event capture, and %PDF- / %%EOF validation.
"""

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout

INVALID_WIN_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
NORMALIZE_RE = re.compile(r"[\s\W_]+", re.UNICODE)
MIN_PDF_BYTES = 10 * 1024

SEARCH_URL = "https://kns.cnki.net/kns8s/defaultresult/index"
SEARCH_INPUT_SEL = "#txt_search:visible, input.search-input:visible"
RESULT_LINK_SEL = "table.result-table-list td.name a.fz14"
PDF_BTN_SEL = "#pdfDown:visible, a[href*='bar.cnki.net']:has-text('PDF下载'):visible"

CAPTCHA_JS = r"""
() => {
  const nodes = document.querySelectorAll('.tencent-captcha-dy__content, .verify-wrap');
  for (const el of nodes) {
    const rect = el.getBoundingClientRect();
    if (rect.width < 180 || rect.height < 120) continue;
    if (rect.top < 0 || rect.left < 0 || rect.top >= window.innerHeight || rect.left >= window.innerWidth) continue;
    let cur = el;
    let visible = true;
    while (cur && cur.nodeType === 1) {
      const cs = window.getComputedStyle(cur);
      if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) === 0) {
        visible = false;
        break;
      }
      cur = cur.parentElement;
    }
    if (visible) return true;
  }
  return false;
}
"""


def norm_title(text: str) -> str:
    return NORMALIZE_RE.sub("", (text or "").lower())


def sanitize_filename(name: str, max_len: int = 80) -> str:
    cleaned = INVALID_WIN_CHARS.sub("", name or "").strip(" ._")
    if len(cleaned) > max_len:
        cleaned = cleaned[:max_len].rstrip(" ._")
    return cleaned or "paper"


def unique_path(dest_dir: Path, filename: str) -> Path:
    p = dest_dir / filename
    if not p.exists():
        return p
    stem, suffix = p.stem, p.suffix or ".pdf"
    i = 2
    while True:
        cand = dest_dir / f"{stem}_{i}{suffix}"
        if not cand.exists():
            return cand
        i += 1


LOGIN_URL_KEYWORDS = ("login.cnki.net", "fsso.cnki.net", "passport.cnki.net", "member.cnki.net", "/login")
LOGIN_TITLE_KEYWORDS = ("用户登录", "机构登录", "校外访问", "CARSI", "统一身份认证")
PAYWALL_TEXT_JS = r"""
() => {
  const txt = (document.body && document.body.innerText) ? document.body.innerText : '';
  const hit = ['请先登录', '请登录', '机构登录', '校外访问', 'CARSI登录', '购买本文', '充值下载', '余额不足', '没有下载权限'];
  const modals = document.querySelectorAll('.login-box, .layui-layer, .modal, .dialog, [class*="login-dialog"], [class*="login-modal"]');
  for (const m of modals) {
    const r = m.getBoundingClientRect();
    if (r.width >= 180 && r.height >= 120) {
      const cs = window.getComputedStyle(m);
      if (cs.display !== 'none' && cs.visibility !== 'hidden' && parseFloat(cs.opacity) !== 0) {
        const mt = m.innerText || '';
        if (hit.some(k => mt.includes(k))) return true;
      }
    }
  }
  return false;
}
"""


def needs_login(page) -> bool:
    try:
        url = (page.url or "").lower()
        title = page.title() or ""
        if any(k in url for k in LOGIN_URL_KEYWORDS):
            return True
        if any(k in title for k in LOGIN_TITLE_KEYWORDS):
            return True
        return bool(page.evaluate(PAYWALL_TEXT_JS))
    except Exception:
        return False


def has_real_captcha(page) -> bool:
    try:
        url = page.url or ""
        title = page.title() or ""
        if "verify/home" in url or "安全验证" in title:
            return True
        return bool(page.evaluate(CAPTCHA_JS))
    except Exception:
        return False


def validate_pdf_bytes(path: Path) -> tuple[bool, str]:
    if not path.exists() or not path.is_file():
        return False, "file_not_found"
    raw = path.read_bytes()
    size = len(raw)
    if size <= MIN_PDF_BYTES:
        return False, f"file_too_small ({size} bytes)"
    if not raw.startswith(b"%PDF-"):
        return False, f"missing_pdf_header ({raw[:8]!r})"
    if b"%%EOF" not in raw[-2048:]:
        return False, "missing_eof_marker"
    return True, "ok"


def log_evt(msg: str) -> None:
    ts = time.strftime("%H:%M:%S")
    ms = int((time.time() % 1) * 1000)
    print(f"[{ts}.{ms:03d}] {msg}", file=sys.stderr, flush=True)


def download_one(context, title: str, dest_dir: Path, timeout_sec: int = 35, custom_name: str = "") -> dict:
    target_norm = norm_title(title)
    captured = {"download": None, "url": ""}

    def on_download(dl):
        log_evt(f"DOWNLOAD_EVENT: url={dl.url} suggested={dl.suggested_filename}")
        captured["download"] = dl
        captured["url"] = dl.url

    def attach(p):
        try:
            p.on("download", on_download)
        except Exception:
            pass

    def on_new_page(p):
        attach(p)

    context.on("page", on_new_page)
    work = context.new_page()
    attach(work)

    detail = None
    keep_open_for_user = False
    try:
        work.goto(SEARCH_URL, wait_until="domcontentloaded", timeout=30_000)
        work.wait_for_timeout(1200)

        if has_real_captcha(work):
            return {"ok": False, "title": title, "reason": "captcha_detected_on_search"}

        inp = work.locator(SEARCH_INPUT_SEL).first
        inp.wait_for(state="visible", timeout=15_000)
        inp.click()
        inp.fill(title)
        inp.press("Enter")
        work.wait_for_timeout(2000)

        if has_real_captcha(work):
            return {"ok": False, "title": title, "reason": "captcha_detected_after_search"}

        links = work.locator(RESULT_LINK_SEL)
        count = links.count()
        if count == 0:
            return {"ok": False, "title": title, "reason": "no_search_results"}

        chosen = None
        chosen_text = ""
        for i in range(min(count, 20)):
            el = links.nth(i)
            txt = (el.text_content() or "").strip()
            if norm_title(txt) == target_norm:
                chosen = el
                chosen_text = txt
                break

        if chosen is None:
            found_titles = [((links.nth(i).text_content() or "").strip()) for i in range(min(count, 5))]
            return {
                "ok": False,
                "title": title,
                "reason": "exact_title_not_found",
                "top_results": found_titles,
            }

        log_evt(f"MATCHED_EXACT_TITLE: {chosen_text}")
        with context.expect_page(timeout=15_000) as ev:
            chosen.click()
        detail = ev.value
        attach(detail)
        detail.wait_for_load_state("domcontentloaded", timeout=30_000)
        detail.wait_for_timeout(1500)

        if has_real_captcha(detail):
            return {"ok": False, "title": title, "reason": "captcha_detected_on_detail"}

        btn = detail.locator(PDF_BTN_SEL).first
        if btn.count() == 0:
            return {"ok": False, "title": title, "reason": "no_pdf_download_button"}

        log_evt("CLICK_PDF_BTN")
        btn.click()

        deadline = time.time() + timeout_sec
        while time.time() < deadline:
            if captured["download"] is not None:
                break
            if has_real_captcha(detail):
                keep_open_for_user = True
                return {"ok": False, "title": title, "reason": "captcha_detected_after_click"}
            # Check detail page and any newly opened popup tabs for login/paywall redirects
            for pg in list(context.pages):
                if needs_login(pg):
                    keep_open_for_user = True
                    return {
                        "ok": False,
                        "title": title,
                        "reason": "login_required",
                        "message": "Detected CNKI login or campus-access prompt. Please log in in the open Chrome window, then tell the AI to continue.",
                        "login_url": pg.url,
                    }
            detail.wait_for_timeout(250)

        dl = captured["download"]
        if dl is None:
            return {"ok": False, "title": title, "reason": "download_event_timeout"}

        filename = custom_name.strip() if custom_name.strip() else dl.suggested_filename
        if not filename.lower().endswith(".pdf"):
            filename = f"{filename}.pdf"
        filename = sanitize_filename(Path(filename).stem) + ".pdf"
        dest_dir.mkdir(parents=True, exist_ok=True)
        out_path = unique_path(dest_dir, filename)

        dl.save_as(str(out_path))
        ok, reason = validate_pdf_bytes(out_path)
        if not ok:
            try:
                out_path.unlink(missing_ok=True)
            except Exception:
                pass
            return {"ok": False, "title": title, "reason": f"invalid_pdf: {reason}"}

        size = out_path.stat().st_size
        log_evt(f"SAVED_VALID_PDF: {out_path} ({size} bytes)")
        return {
            "ok": True,
            "title": chosen_text,
            "path": str(out_path),
            "size_bytes": size,
            "download_url": captured["url"],
            "valid_pdf": True,
        }
    except PlaywrightTimeout as e:
        return {"ok": False, "title": title, "reason": f"timeout: {e}"}
    except Exception as e:
        return {"ok": False, "title": title, "reason": f"error: {e}"}
    finally:
        try:
            context.remove_listener("page", on_new_page)
        except Exception:
            pass
        for pg in (detail, work):
            if pg is not None and not keep_open_for_user:
                try:
                    pg.close()
                except Exception:
                    pass


def main() -> int:
    os.environ["NO_PROXY"] = "127.0.0.1,localhost"
    parser = argparse.ArgumentParser(description="Download a CNKI paper PDF via external Chrome CDP.")
    parser.add_argument("--title", required=True, help="Exact paper title to search and match")
    parser.add_argument("--dest-dir", required=True, help="Target directory for PDF")
    parser.add_argument("--port", type=int, default=9223, help="Chrome CDP port (default: 9223)")
    parser.add_argument("--filename", default="", help="Optional output filename")
    parser.add_argument("--timeout", type=int, default=35, help="Download event timeout in seconds")
    args = parser.parse_args()

    dest_dir = Path(args.dest_dir)
    cdp_url = f"http://127.0.0.1:{args.port}"

    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(cdp_url)
        context = browser.contexts[0] if browser.contexts else browser.new_context(accept_downloads=True)
        result = download_one(context, args.title, dest_dir, timeout_sec=args.timeout, custom_name=args.filename)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
