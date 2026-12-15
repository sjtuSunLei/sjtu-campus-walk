"""Read inert HTML/text; never execute downloaded scripts or instructions."""
import hashlib
import re
from html.parser import HTMLParser


def sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def compact(text: str) -> str:
    return re.sub(r'\s+', '', text).replace('\u200b', '')


class VisibleText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ignored = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style'):
            self.ignored += 1

    def handle_endtag(self, tag):
        if tag in ('script', 'style') and self.ignored:
            self.ignored -= 1
        elif not self.ignored:
            self.parts.append('\n')

    def handle_data(self, data):
        if not self.ignored:
            self.parts.append(data)


def plain_text(content: bytes, format: str) -> str:
    text = content.decode('utf-8-sig', errors='strict')
    if format == 'html':
        parser = VisibleText()
        parser.feed(text)
        return ''.join(parser.parts)
    if format not in ('markdown', 'text'):
        raise ValueError('Unsupported extraction format')
    return text


def comparison_content(content: bytes, comparison: dict) -> bytes:
    """Compare full Markdown bytes or a complete declared HTML article region.

    Region bounds keep counters/navigation out of evidence comparisons. Missing
    bounds are extraction failures, never evidence of unchanged content.
    """
    if comparison['mode'] == 'bytes':
        return content
    if comparison['mode'] != 'html_region':
        raise ValueError('Unsupported comparison mode')
    text = compact(plain_text(content, 'html'))
    start, end = compact(comparison['start']), compact(comparison['end'])
    left = text.find(start)
    right = text.find(end, left + len(start))
    if left < 0 or right < 0:
        raise ValueError('Article boundary not found; recheck extraction/source')
    return text[left:right + len(end)].encode('utf-8')
