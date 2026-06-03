#!/usr/bin/env python3
"""Lightweight DDG search via curl + socks proxy. Single request, no concurrency."""
import subprocess, json, sys, os, re

PROXY = os.getenv("DDGS_PROXY", "socks5://127.0.0.1:10808")

def search(query: str, max_results: int = 5) -> list[dict]:
    url = f"https://lite.duckduckgo.com/lite/?q={query}"
    try:
        r = subprocess.run(
            ["curl", "-x", PROXY, "-sL", "--max-time", "12",
             "-H", "User-Agent: Mozilla/5.0 (X11; Linux x86_64)",
             url],
            capture_output=True, text=True, timeout=15
        )
    except Exception as e:
        return [{"error": str(e)}]

    html = r.stdout
    # Parse DDG lite results: <a rel="nofollow" href="URL">TITLE</a>
    # followed by <span class="link-text">DISPLAY_URL</span> and snippet in next <td>
    results = []
    # Find result blocks
    links = re.findall(
        r'<a\s+rel="nofollow"\s+[^>]*href="([^"]+)"[^>]*>(.*?)</a>',
        html, re.DOTALL
    )
    snippets = re.findall(
        r'<td\s+class="result-snippet"[^>]*>(.*?)</td>',
        html, re.DOTALL
    )

    for i, (href, title) in enumerate(links[:max_results]):
        title = re.sub(r'<[^>]+>', '', title).strip()
        snippet = re.sub(r'<[^>]+>', '', snippets[i] if i < len(snippets) else '').strip()
        results.append({
            "title": title,
            "url": href,
            "snippet": snippet[:300]
        })
    return results


if __name__ == "__main__":
    q = sys.argv[1] if len(sys.argv) > 1 else "test"
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 5
    print(json.dumps(search(q, n), ensure_ascii=False, indent=2))
