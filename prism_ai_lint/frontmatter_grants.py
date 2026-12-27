"""What the frontmatter of a skill, command or subagent switches on, in every YAML form Claude Code accepts."""

from __future__ import annotations

import re


class FrontmatterGrants:
    """Read the grants of one frontmatter without a YAML parser. A form this class cannot read for sure is listed
    in `unreadable`, so a caller can refuse it instead of missing a grant."""

    KEY_RE = re.compile(r"^([A-Za-z_][\w-]*)[ \t]*:(?=[ \t]|$)(.*)$")
    NEWLINE_RE = re.compile(r"\r\n|\r|\n")  # the YAML 1.2 line breaks
    # Characters another reader could take for a line break: the same text would then hold other keys.
    ODD_BREAK_RE = re.compile("[\x00\x0b\x0c\x1c-\x1e\x85\u2028\u2029]")
    COMMENT_RE = re.compile(r"(?m)(?:^|(?<=\s))#.*$")
    ALIAS_RE = re.compile(r"(?m)(?:^|[\s\[,:{])[*&]\w|(?:^|[\s\[,:{])!\S|<<")
    PREFIX_RE = re.compile(r"[ \t]*(?:-[ \t]+|[\w-]+:[ \t]+)*")  # list dashes and nested keys before a value
    QUOTED = r"\"(?:[^\"\\]|\\.)*\"|'(?:[^']|'')*'"
    CLOSED_RE = re.compile(rf"(?:{QUOTED})\s*(?:#.*)?")
    QUOTED_RE = re.compile(QUOTED)
    INNER_OPENING_RE = re.compile(r"[:?-][ \t]+[\"'\[{]")  # after a key PREFIX_RE does not know, such as `a.b:`
    BLOCK_TEXT_RE = re.compile(r"[|>][+-]?\d?[+-]?\s*(?:#.*)?")
    CONTINUATION = (" ", "\t", "-", "#", "]", "}")  # start of a line that belongs to the key above, or a comment
    YAML_MARKS = frozenset({"-", ">", "|", ">-", "|-", ">+", "|+"})
    LIST_KEYS = ("allowed-tools", "tools", "allowed_tools", "allowedTools", "disallowed-tools", "disallowedTools")
    BLOCK_KEYS = ("hooks", "mcpServers", "memory")  # judged as a whole: any change counts
    TRUE = frozenset({"true", "yes", "on", "1"})
    SAFE_MODES = frozenset({"default", "manual", "plan", "dontAsk"})  # none of them skips a prompt

    def __init__(self, text: str) -> None:
        self.unreadable: set[str] = set()
        self._raw: dict[str, str] = {}
        self.block = self._block_of(text)
        self._read_keys()
        self._check_judged_values()

    def _block_of(self, text: str) -> str:
        """The lines between the two `---`. `on_first_line` is False when Claude Code ignores the block."""
        body = text.lstrip("\ufeff \t\r\n")
        lines = self.NEWLINE_RE.split(body)
        self.on_first_line = body == text and lines[0].rstrip(" \t") == "---"
        if not body.startswith("---"):
            return ""
        end = next((i for i, line in enumerate(lines[1:], 1) if line.rstrip(" \t") == "---"), None)
        if end is None:
            self.unreadable.add("no closing ---")
        block = lines[1 : end or len(lines)]
        if lines[0].rstrip(" \t") != "---":
            self.unreadable.add(lines[0])
        # A reader that looks for `---` anywhere, not on a line of its own, would stop at one of these.
        self.unreadable |= {line.strip() for line in block if line.lstrip().startswith("---") or line.endswith("---")}
        return "\n".join(block)

    def _read_keys(self) -> None:
        if self.ODD_BREAK_RE.search(self.block):
            self.unreadable.add("unusual line break character")
        parts: dict[str, list[str]] = {}
        key, is_text = "", False
        for line in self.block.split("\n"):
            if m := self.KEY_RE.match(line):
                key, value = m.group(1), m.group(2).strip()
                is_text = bool(self.BLOCK_TEXT_RE.fullmatch(value))
                if key in parts:  # parsers disagree: first, last or an error
                    self.unreadable.add(f"repeated key {key}")
                parts.setdefault(key, []).append(m.group(2))
                self._check_closed(line, value)
            elif not line.strip() or (line.startswith("#") and not key):
                continue
            elif line.startswith(self.CONTINUATION) and key:
                parts[key].append(line)
                if not (is_text and line[0] in " \t"):
                    value = self.PREFIX_RE.sub("", line, count=1)
                    self._check_closed(line, value)
                    if value[:1] not in ("'", '"', "[", "{") and self.INNER_OPENING_RE.search(value):
                        self.unreadable.add(line.strip())
            else:
                self.unreadable.add(line.strip())
        self._raw = {k: "\n".join(v) for k, v in parts.items()}

    def _check_closed(self, line: str, value: str) -> None:
        """A quote or bracket left open on its line can turn the keys below it into text."""
        if value[:1] in ("'", '"'):
            closed = bool(self.CLOSED_RE.fullmatch(value))
        elif value[:1] in ("[", "{"):
            bare = self.QUOTED_RE.sub("", value)
            closed = bare.count("[") == bare.count("]") and bare.count("{") == bare.count("}")
            closed = closed and not set("'\"") & set(bare)
        else:
            return
        if not closed:
            self.unreadable.add(line.strip())

    def _check_judged_values(self) -> None:
        for key in (*self.LIST_KEYS, *self.BLOCK_KEYS, "permissionMode", "disable-model-invocation"):
            raw = self._raw.get(key, "")
            odd = self.ALIAS_RE.search(raw)
            if key in self.LIST_KEYS and not odd:
                odd_token = any(t.endswith(":") or t.startswith("{") for t in self.tokens(key))
                odd = odd_token or re.search(r"(?m)['\"].*#", raw)
            if odd:
                self.unreadable.add(f"{key}: {raw.strip()}")

    def raw(self, key: str) -> str:
        return self._raw.get(key, "").strip()

    def tokens(self, key: str) -> set[str]:
        """The rules or names listed under key: inline, quoted, `[a, b]`, `- item` or folded. A rule is one token.
        Words of a comment count."""
        return self._split(self._raw.get(key, ""))

    def kept(self, key: str) -> set[str]:
        """The same without comments."""
        return self._split(self.COMMENT_RE.sub("", self._raw.get(key, "")))

    def added_since(self, before: FrontmatterGrants, key: str) -> set[str]:
        """What key lists now and did not before. A word that was only in a comment is new."""
        return (self.tokens(key) - before.tokens(key)) | (self.kept(key) - before.kept(key))

    def is_on(self, key: str) -> bool:
        return self.COMMENT_RE.sub("", self._raw.get(key, "")).strip().strip("'\"").lower() in self.TRUE

    def _split(self, text: str) -> set[str]:
        tokens: set[str] = set()
        current: list[str] = []
        depth = 0
        for char in text + "\n":
            if depth <= 0 and char in " \t\r\n,[]":
                tokens.add("".join(current).strip("'\""))
                current, depth = [], 0
                continue
            depth += (char == "(") - (char == ")")
            current.append(char)
        tokens.add("".join(current).strip("'\"\r\n"))  # an unclosed parenthesis swallows the rest: never known
        return tokens - self.YAML_MARKS - {""}

    def loose_mode(self, key: str = "permissionMode") -> set[str]:
        """What a permission mode key holds when it is not exactly one mode that keeps the prompts."""
        mode = self.kept(key)
        return set() if len(mode) <= 1 and mode <= self.SAFE_MODES else mode
