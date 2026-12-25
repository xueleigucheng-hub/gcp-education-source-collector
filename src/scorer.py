"""Rank short, reviewable passages. Never infer a curriculum level."""
import re

DIRECT = re.compile(
    r"药物临床试验质量管理规范|(?<![A-Za-z0-9])(?:ICH[- ]?)?GCP(?![A-Za-z0-9])"
    r"|good\s+clinical\s+practice", re.I
)
RELATED = re.compile(r"药物临床试验|临床试验|临床研究")
TEACHING = re.compile(r"课程|教学|学时|学分|大纲|培养方案|授课|见习|实训|course|syllabus", re.I)


def passages(text, radius=100):
    """Return one context per non-overlapping window, in reading order."""
    text = " ".join(text.split())
    matches = sorted([*DIRECT.finditer(text), *RELATED.finditer(text)], key=lambda m: m.start())
    covered = 0
    for match in matches:
        if match.start() < covered:
            continue
        first = max(0, match.start() - radius)
        covered = min(len(text), match.end() + radius)
        excerpt = text[first:covered]
        direct = DIRECT.search(excerpt)
        teaching = TEACHING.search(excerpt)
        if not direct and not teaching:
            continue
        if direct and teaching:
            reason = "GCP 与教学词邻近"
        elif direct:
            reason = "仅 GCP 词，需核实语境"
        else:
            reason = "仅临床研究相关教学词"
        yield {
            "reason": reason, "excerpt": excerpt, "offset": first + 1,
            "hit": (direct or match).group(), "context": teaching.group() if teaching else "",
        }
