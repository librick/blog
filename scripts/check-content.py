#!/usr/bin/env python3

import argparse
import os
import re
import sys

VENDORED_WHEEL_PATHS = [
    os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "third_party",
        wheel,
    )
    for wheel in (
        "markdown_it_py-4.2.0-py3-none-any.whl",
        "mdurl-0.1.2-py3-none-any.whl",
        "spylls-0.1.7-py2.py3-none-any.whl",
    )
]
for wheel_path in VENDORED_WHEEL_PATHS:
    if not os.path.isfile(wheel_path):
        sys.stderr.write(f"missing vendored wheel: {wheel_path}\n")
        sys.exit(2)
sys.path[:0] = VENDORED_WHEEL_PATHS

from markdown_it import MarkdownIt  # noqa: E402

DELIMITER = "---"
HTML_TAG_PATTERN = re.compile(r"<\s*/?\s*[a-zA-Z]")
PLAIN_TEXT_WEB_URL_PATTERN = re.compile(r"https?://\S", re.IGNORECASE)
PLAIN_TEXT_FTP_URL_PATTERN = re.compile(r"ftp://\S", re.IGNORECASE)
PLAIN_TEXT_WWW_HOSTNAME_PATTERN = re.compile(r"\bwww\.\S", re.IGNORECASE)
PLAIN_TEXT_EMAIL_ADDRESS_PATTERN = re.compile(
    r"(?<![^\s(~*_'\"])[A-Za-z0-9][A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]*@"
    r"[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)+"
    r"(?![A-Za-z0-9_-])"
)
CURLY_SINGLE_QUOTE_PATTERN = re.compile("[\u2018\u2019]")
CURLY_DOUBLE_QUOTE_PATTERN = re.compile("[\u201c\u201d]")
ABSOLUTE_INTERNAL_URL_PATTERN = re.compile(
    r"https?://(?:www\.)?juniperspring\.org(?:[/?#]|$)", re.IGNORECASE
)
ROOT_RELATIVE_URL_PATTERN = re.compile(r"/(?!/)")
SPACED_HYPHEN_PATTERN = re.compile(r"\s-+\s")
SPACED_EN_DASH_PATTERN = re.compile("\\s\u2013+\\s")
EM_DASH = "\u2014"

RULES = []


def rule(function):
    RULES.append(function)
    return function


def without_frontmatter(text):
    lines = text.split("\n")
    if lines[0] != DELIMITER or DELIMITER not in lines[1:]:
        return text
    closing_index = lines.index(DELIMITER, 1)
    return "\n".join([""] * (closing_index + 1) + lines[closing_index + 1 :])


def record_inline_positions(state):
    for token in reversed(state.tokens):
        if "position" in token.meta:
            break
        token.meta["position"] = getattr(state, "last_position", 0)


def record_inline_position(state, silent):
    if not silent:
        record_inline_positions(state)
        state.last_position = state.pos
    return False


def parse(text):
    parser = MarkdownIt("commonmark")
    parser.inline.ruler.before("text", "record_position", record_inline_position)
    parser.inline.ruler2.before(
        "balance_pairs", "record_positions", record_inline_positions
    )
    return parser.parse(without_frontmatter(text))


def first_line(token):
    return token.map[0] + 1


def inline_children(tokens):
    for token in tokens:
        for child in token.children or []:
            offset = token.content[: child.meta["position"]].count("\n")
            yield child, first_line(token) + offset


def html_tokens(tokens):
    for token in tokens:
        if token.type == "html_block":
            yield token, first_line(token)
    for child, line in inline_children(tokens):
        if child.type == "html_inline":
            yield child, line


def link_texts(tokens):
    children = list(inline_children(tokens))
    for index, (child, line) in enumerate(children):
        if child.type != "link_open":
            continue
        text = ""
        for inner, _ in children[index + 1 :]:
            if inner.type == "link_close":
                break
            if inner.type in ("text", "code_inline"):
                text += inner.content
        yield child, text, line


def lines_where_unlinked_text_matches(tokens, pattern):
    lines = []
    link_depth = 0
    for child, line in inline_children(tokens):
        if child.type == "link_open":
            link_depth += 1
        elif child.type == "link_close":
            link_depth -= 1
        elif child.type == "text" and link_depth == 0 and pattern.search(child.content):
            lines.append(line)
    return sorted(set(lines))


def heading_texts(tokens):
    for index, token in enumerate(tokens):
        if token.type == "heading_open":
            text = "".join(
                child.content
                for child in tokens[index + 1].children
                if child.type == "text"
            )
            yield text, first_line(token)


@rule
def forbid_level_one_headings(tokens):
    return [
        first_line(token)
        for token in tokens
        if token.type == "heading_open" and token.tag == "h1"
    ]


@rule
def forbid_html_tags(tokens):
    return [
        line
        for token, line in html_tokens(tokens)
        if HTML_TAG_PATTERN.search(token.content)
    ]


@rule
def forbid_skipped_heading_levels(tokens):
    lines = []
    previous_level = 1
    for token in tokens:
        if token.type == "heading_open":
            level = int(token.tag[1:])
            if level > previous_level + 1:
                lines.append(first_line(token))
            previous_level = level
    return lines


@rule
def forbid_http_links(tokens):
    return [
        line
        for child, line in inline_children(tokens)
        if child.type == "link_open"
        and child.attrs.get("href", "").lower().startswith("http://")
    ]


@rule
def forbid_empty_link_targets(tokens):
    return [
        line
        for child, line in inline_children(tokens)
        if child.type == "link_open" and child.attrs.get("href", "").strip() == ""
    ]


@rule
def forbid_bare_fragment_link_targets(tokens):
    return [
        line
        for child, line in inline_children(tokens)
        if child.type == "link_open" and child.attrs.get("href", "").strip() == "#"
    ]


@rule
def forbid_duplicate_headings(tokens):
    seen = set()
    lines = []
    for index, token in enumerate(tokens):
        if token.type != "heading_open":
            continue
        text = " ".join(tokens[index + 1].content.split()).lower()
        if text in seen:
            lines.append(first_line(token))
        seen.add(text)
    return lines


@rule
def require_fenced_code_block_language(tokens):
    return [
        first_line(token)
        for token in tokens
        if token.type == "fence" and token.info.strip() == ""
    ]


@rule
def forbid_indented_code_blocks(tokens):
    return [first_line(token) for token in tokens if token.type == "code_block"]


@rule
def require_archived_links_to_web_archive(tokens):
    return [
        line
        for link, text, line in link_texts(tokens)
        if text.strip().lower() == "archived"
        and not link.attrs.get("href", "").startswith("https://web.archive.org/web/")
    ]


@rule
def forbid_url_autolinks(tokens):
    return [
        line
        for link, text, line in link_texts(tokens)
        if link.markup == "autolink" and ":" in text
    ]


@rule
def forbid_email_autolinks(tokens):
    return [
        line
        for link, text, line in link_texts(tokens)
        if link.markup == "autolink" and ":" not in text
    ]


@rule
def forbid_plain_text_web_urls(tokens):
    return lines_where_unlinked_text_matches(tokens, PLAIN_TEXT_WEB_URL_PATTERN)


@rule
def forbid_plain_text_ftp_urls(tokens):
    return lines_where_unlinked_text_matches(tokens, PLAIN_TEXT_FTP_URL_PATTERN)


@rule
def forbid_plain_text_www_hostnames(tokens):
    return lines_where_unlinked_text_matches(tokens, PLAIN_TEXT_WWW_HOSTNAME_PATTERN)


@rule
def forbid_plain_text_email_addresses(tokens):
    return lines_where_unlinked_text_matches(tokens, PLAIN_TEXT_EMAIL_ADDRESS_PATTERN)


@rule
def forbid_curly_single_quotes(tokens):
    return sorted(
        {
            line
            for child, line in inline_children(tokens)
            if child.type == "text" and CURLY_SINGLE_QUOTE_PATTERN.search(child.content)
        }
    )


@rule
def forbid_curly_double_quotes(tokens):
    return sorted(
        {
            line
            for child, line in inline_children(tokens)
            if child.type == "text" and CURLY_DOUBLE_QUOTE_PATTERN.search(child.content)
        }
    )


@rule
def forbid_underscores_for_em(tokens):
    return sorted(
        {
            line
            for child, line in inline_children(tokens)
            if child.type == "em_open" and child.markup == "_"
        }
    )


@rule
def forbid_underscores_for_strong(tokens):
    return sorted(
        {
            line
            for child, line in inline_children(tokens)
            if child.type == "strong_open" and child.markup == "__"
        }
    )


@rule
def forbid_absolute_internal_links(tokens):
    return [
        line
        for child, line in inline_children(tokens)
        if child.type == "link_open"
        and ABSOLUTE_INTERNAL_URL_PATTERN.match(child.attrs.get("href", ""))
    ]


@rule
def forbid_root_relative_internal_links(tokens):
    return [
        line
        for child, line in inline_children(tokens)
        if child.type == "link_open"
        and ROOT_RELATIVE_URL_PATTERN.match(child.attrs.get("href", ""))
    ]


@rule
def forbid_spaced_hyphens_in_headings(tokens):
    return [
        line
        for text, line in heading_texts(tokens)
        if SPACED_HYPHEN_PATTERN.search(text)
    ]


@rule
def forbid_spaced_en_dashes_in_headings(tokens):
    return [
        line
        for text, line in heading_texts(tokens)
        if SPACED_EN_DASH_PATTERN.search(text)
    ]


@rule
def forbid_em_dashes_in_headings(tokens):
    return [line for text, line in heading_texts(tokens) if EM_DASH in text]


def parse_arguments(arguments):
    parser = argparse.ArgumentParser(prog="check-content.py", allow_abbrev=False)
    parser.add_argument("--file-paths", nargs="+", required=True)
    return parser.parse_args(arguments)


def read_file(file_path):
    if not os.path.isfile(file_path):
        return None, f"not a regular file: {file_path}"
    try:
        with open(file_path, "rb") as file:
            data = file.read()
    except OSError:
        return None, f"failed to read file: {file_path}"
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return None, f"file is not valid utf-8: {file_path}"
    return text, None


def find_violations(file_path, text):
    tokens = parse(text)
    return sorted(
        {
            (line_number, rule_index, f"{file_path}:{line_number}: {function.__name__}")
            for rule_index, function in enumerate(RULES)
            for line_number in function(tokens)
        }
    )


def main(arguments):
    file_paths = parse_arguments(arguments).file_paths
    texts = []
    errors = []
    for file_path in file_paths:
        text, error = read_file(file_path)
        if error is None:
            texts.append((file_path, text))
        else:
            errors.append(error)
    if errors:
        sys.stderr.write("".join(error + "\n" for error in errors))
        return 2
    report = []
    for file_path, text in texts:
        report.extend(line for _, _, line in find_violations(file_path, text))
    if not report:
        return 0
    sys.stdout.write("".join(line + "\n" for line in report))
    return 1


if __name__ == "__main__":
    try:
        status = main(sys.argv[1:])
    except Exception as error:
        sys.stderr.write(f"unexpected error: {error!r}\n")
        status = 2
    sys.exit(status)
