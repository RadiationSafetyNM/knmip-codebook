"""대한핵의학회 홈페이지의 「보험관련」·「고시관련」 게시판에서 새 글을 찾는다 — 신규 검사(고시) 후보 알림용.

    uv run python scripts/ksnm_board.py [--pages 3] [--find PSMA]

- 두 게시판은 회원 로그인이 있어야 열리고, 로그인 상태는 브라우저를 닫으면 사라진다(로그인 유지 기능 없음).
  그래서 실행할 때마다 로그인하고, 글 목록만 읽은 뒤 로그아웃한다. 글 본문과 첨부는 받지 않는다.
- 로그인 정보: ~/.config/ksnm-watch/login.toml (id, passwd — 본인만 읽기). 저장소·vault 에 두지 않는다.
  이 스크립트는 그 값을 화면·기록·출력 파일 어디에도 쓰지 않는다.
- 출력: data/nmstat/ksnm_board.json (git 제외 — 회원용 게시판의 글 제목이라 공개 저장소에 두지 않는다).
  지난번에 없던 글을 「새 글」로 보여 준다. --find 는 받아 둔 제목에서 낱말을 찾는다.
- kimbi 에서만 돌린다(하루 한 번 이하). 자동 실행(GitHub)에는 올리지 않는다.
"""
import argparse
import html
import http.cookiejar
import json
import re
import sys
import time
import tomllib
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data/nmstat/ksnm_board.json"
LOGIN = Path.home() / ".config/ksnm-watch/login.toml"
SITE = "https://www.ksnm.or.kr"
BOARDS = {"insur": "보험관련", "add_bbs15": "고시관련"}


class Site:
    def __init__(self) -> None:
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.opener.addheaders = [("User-Agent", "Mozilla/5.0 (ksnm-board-watch)")]

    def get(self, path: str, data: dict | None = None) -> str:
        body = urllib.parse.urlencode(data).encode() if data else None
        with self.opener.open(SITE + path, body, timeout=30) as r:
            return r.read().decode("utf-8", "ignore")

    def login(self) -> None:
        if LOGIN.stat().st_mode & 0o077:
            sys.exit(f"{LOGIN} 을 본인만 읽게 해야 합니다(chmod 600).")
        cred = tomllib.loads(LOGIN.read_text(encoding="utf-8"))
        if not cred.get("id") or not cred.get("passwd"):
            sys.exit(f"{LOGIN} 에 id 와 passwd 를 적어 주세요.")
        self.get("/member/login_ok.php", {"url": "/bbs/index.html?code=insur", "id": cred["id"], "passwd": cred["passwd"]})
        if not self.opened(self.get("/bbs/?code=insur")):
            sys.exit("로그인 실패 — 아이디·비밀번호를 확인해 주세요.")

    @staticmethod
    def opened(page: str) -> bool:
        return "/member/?url=" not in page[:300]

    def logout(self, page: str) -> None:
        m = re.search(r'href="([^"]*logout[^"]*)"', page)
        if m:
            try:
                self.get(html.unescape(m.group(1)) if m.group(1).startswith("/") else "/member/" + m.group(1))
            except Exception:
                pass


def posts(page: str) -> list[dict]:
    """목록 한 쪽의 글. 줄(<tr>)마다 글 번호·제목·날짜를 읽는다."""
    out = []
    for tr in re.findall(r"<tr.*?</tr>", page, re.S):
        m = re.search(r'/bbs/index\.html\?[^"]*?number=(\d+)[^"]*?mode=view[^"]*"[^>]*>(.*?)</a>', tr, re.S)
        if not m:
            continue
        title = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", m.group(2)))).strip()
        d = re.search(r"(20\d\d)[-./](\d{1,2})[-./](\d{1,2})", re.sub(r"<[^>]+>", " ", tr))
        if title:
            out.append({"number": int(m.group(1)), "title": title,
                        "date": f"{d.group(1)}-{int(d.group(2)):02d}-{int(d.group(3)):02d}" if d else None})
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", type=int, default=3, help="게시판마다 읽을 목록 쪽 수(처음 받을 때는 크게)")
    ap.add_argument("--find", help="받아 둔 제목에서 찾을 낱말(사이트에 접속하지 않음)")
    a = ap.parse_args()
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"boards": {}}
    if a.find:
        for code, name in BOARDS.items():
            for p in old["boards"].get(code, []):
                if a.find.lower() in p["title"].lower():
                    print(f"{name} {p['date']} #{p['number']} {p['title']}")
        return

    site = Site()
    site.login()
    last = ""
    try:
        for code, name in BOARDS.items():
            have = {p["number"]: p for p in old["boards"].get(code, [])}
            fresh = []
            for page in range(1, a.pages + 1):
                last = site.get(f"/bbs/?code={code}&page={page}")
                if not site.opened(last):
                    sys.exit(f"{name}: 목록이 열리지 않음(로그인이 풀림)")
                rows = posts(last)
                if not rows:
                    break
                for p in rows:
                    if p["number"] not in have:
                        have[p["number"]] = p
                        fresh.append(p)
                time.sleep(1)
            old["boards"][code] = sorted(have.values(), key=lambda p: -p["number"])
            print(f"{name}: 받아 둔 글 {len(have)}개, 새 글 {len(fresh)}개")
            for p in sorted(fresh, key=lambda p: -p["number"])[:30]:
                print(f"  {p['date']} #{p['number']} {p['title']}")
    finally:
        site.logout(last)
    old["checked"] = date.today().isoformat()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(old, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
