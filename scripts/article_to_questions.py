#!/usr/bin/env python3
"""Convert an article (URL or file) into questions grouped by section.

Usage:
    python scripts/article_to_questions.py <url-or-file-or-markdown>
    python scripts/article_to_questions.py --test
"""
import sys
import re
import anthropic
import requests
from bs4 import BeautifulSoup

SYSTEM = (
    "You are a question extractor. Given a section of an article, extract the key "
    "factual claims and rewrite each as a clear, standalone question a reader might "
    "search for. Output one question per line. No numbering, no preamble, no bullet points."
)


def fetch(source: str) -> tuple[str, str]:
    """Fetch content from URL or file. Returns (content, 'html'|'markdown')."""
    if source.startswith(("http://", "https://")):
        r = requests.get(source, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
        return r.text, "html"
    with open(source) as f:
        return f.read(), "markdown"


def split_sections(content: str, content_type: str) -> list[tuple[str, str]]:
    """Split content into (header, body) pairs on h1/h2/h3 boundaries."""
    sections: list[tuple[str, str]] = []

    if content_type == "html":
        soup = BeautifulSoup(content, "html.parser")
        current_header = "Introduction"
        current_body: list[str] = []
        for tag in soup.find_all(["h1", "h2", "h3", "p", "li"]):
            if tag.name in ("h1", "h2", "h3"):
                if current_body:
                    sections.append((current_header, " ".join(current_body)))
                current_header = tag.get_text(strip=True)
                current_body = []
            else:
                text = tag.get_text(strip=True)
                if text:
                    current_body.append(text)
        if current_body:
            sections.append((current_header, " ".join(current_body)))
    else:
        current_header = "Introduction"
        current_body = []
        for line in content.splitlines():
            m = re.match(r"^#{1,3}\s+(.+)", line)
            if m:
                if current_body:
                    sections.append((current_header, "\n".join(current_body)))
                current_header = m.group(1)
                current_body = []
            else:
                current_body.append(line)
        if current_body:
            sections.append((current_header, "\n".join(current_body)))

    return [(h, b) for h, b in sections if b.strip()]


def section_to_questions(client: anthropic.Anthropic, header: str, body: str) -> str:
    with client.messages.stream(
        model="claude-opus-4-8",
        max_tokens=1024,
        thinking={"type": "adaptive"},
        system=SYSTEM,
        messages=[{"role": "user", "content": f"Section: {header}\n\n{body}"}],
    ) as stream:
        msg = stream.get_final_message()
    text_blocks = [b for b in msg.content if b.type == "text"]
    return text_blocks[-1].text if text_blocks else ""


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: article_to_questions.py <url-or-file>", file=sys.stderr)
        sys.exit(1)

    source = sys.argv[1]
    client = anthropic.Anthropic()

    print(f"Fetching: {source}", file=sys.stderr)
    content, content_type = fetch(source)
    sections = split_sections(content, content_type)
    print(f"Found {len(sections)} sections", file=sys.stderr)

    for header, body in sections:
        print(f"\n## {header}")
        questions = section_to_questions(client, header, body)
        print(questions)


if __name__ == "__main__":
    if "--test" in sys.argv:
        md = "# Intro\nFoo bar baz.\n## Details\nQux quux corge."
        secs = split_sections(md, "markdown")
        assert len(secs) == 2, secs
        assert secs[0][0] == "Intro"
        assert secs[1][0] == "Details"
        html = "<h1>A</h1><p>Hello world.</p><h2>B</h2><p>Second section.</p>"
        hsecs = split_sections(html, "html")
        assert len(hsecs) == 2, hsecs
        assert hsecs[0][0] == "A"
        print("OK")
    else:
        main()
