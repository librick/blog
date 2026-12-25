#!/usr/bin/env python3

import argparse
import os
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
    )
]
for wheel_path in VENDORED_WHEEL_PATHS:
    if not os.path.isfile(wheel_path):
        sys.stderr.write(f"missing vendored wheel: {wheel_path}\n")
        sys.exit(2)
sys.path[:0] = VENDORED_WHEEL_PATHS

from markdown_it import MarkdownIt  # noqa: E402

DELIMITER = "---"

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


def parse(text):
    return MarkdownIt("commonmark").enable("table").parse(without_frontmatter(text))


def first_line(token):
    return token.map[0] + 1


def block_indexes_directly_after_headings(tokens):
    for index, token in enumerate(tokens[:-3]):
        block = tokens[index + 3]
        if token.type == "heading_open" and block.map and block.map[0] == token.map[1]:
            yield index + 3, first_line(token)


def previous_sibling_index(tokens, index):
    level = tokens[index].level
    for previous_index in range(index - 1, -1, -1):
        previous = tokens[previous_index]
        if previous.level < level:
            return None
        if previous.level == level and previous.nesting >= 0:
            return previous_index
    return None


def block_indexes_directly_before(tokens, types):
    for index, token in enumerate(tokens):
        if token.type not in types:
            continue
        previous_index = previous_sibling_index(tokens, index)
        last_line = next((t.map[1] for t in reversed(tokens[:index]) if t.map), None)
        if previous_index is not None and last_line == token.map[0]:
            yield previous_index, first_line(token)


def block_indexes_directly_before_headings(tokens):
    return block_indexes_directly_before(tokens, ("heading_open",))


def is_image_paragraph(tokens, index):
    if tokens[index].type != "paragraph_open":
        return False
    children = tokens[index + 1].children
    return any(child.type == "image" for child in children) and all(
        child.type in ("image", "softbreak")
        or (child.type == "text" and not child.content.strip())
        for child in children
    )


@rule
def require_blank_line_between_heading_and_paragraph(tokens):
    return [
        line
        for index, line in block_indexes_directly_after_headings(tokens)
        if tokens[index].type == "paragraph_open"
        and not is_image_paragraph(tokens, index)
    ]


@rule
def require_blank_line_between_heading_and_list(tokens):
    return [
        line
        for index, line in block_indexes_directly_after_headings(tokens)
        if tokens[index].type in ("bullet_list_open", "ordered_list_open")
    ]


@rule
def require_blank_line_between_heading_and_heading(tokens):
    return [
        line
        for index, line in block_indexes_directly_after_headings(tokens)
        if tokens[index].type == "heading_open"
    ]


@rule
def require_blank_line_between_heading_and_table(tokens):
    return [
        line
        for index, line in block_indexes_directly_after_headings(tokens)
        if tokens[index].type == "table_open"
    ]


@rule
def require_blank_line_between_heading_and_code_block(tokens):
    return [
        line
        for index, line in block_indexes_directly_after_headings(tokens)
        if tokens[index].type in ("fence", "code_block")
    ]


@rule
def require_blank_line_between_heading_and_blockquote(tokens):
    return [
        line
        for index, line in block_indexes_directly_after_headings(tokens)
        if tokens[index].type == "blockquote_open"
    ]


@rule
def require_blank_line_between_heading_and_image(tokens):
    return [
        line
        for index, line in block_indexes_directly_after_headings(tokens)
        if is_image_paragraph(tokens, index)
    ]


@rule
def require_blank_line_between_heading_and_horizontal_rule(tokens):
    return [
        line
        for index, line in block_indexes_directly_after_headings(tokens)
        if tokens[index].type == "hr"
    ]


@rule
def require_blank_line_between_heading_and_html_block(tokens):
    return [
        line
        for index, line in block_indexes_directly_after_headings(tokens)
        if tokens[index].type == "html_block"
    ]


@rule
def require_blank_line_between_paragraph_and_heading(tokens):
    return [
        line
        for index, line in block_indexes_directly_before_headings(tokens)
        if tokens[index].type == "paragraph_open"
        and not is_image_paragraph(tokens, index)
    ]


@rule
def require_blank_line_between_image_and_heading(tokens):
    return [
        line
        for index, line in block_indexes_directly_before_headings(tokens)
        if is_image_paragraph(tokens, index)
    ]


@rule
def require_blank_line_between_list_and_heading(tokens):
    return [
        line
        for index, line in block_indexes_directly_before_headings(tokens)
        if tokens[index].type in ("bullet_list_open", "ordered_list_open")
    ]


@rule
def require_blank_line_between_table_and_heading(tokens):
    return [
        line
        for index, line in block_indexes_directly_before_headings(tokens)
        if tokens[index].type == "table_open"
    ]


@rule
def require_blank_line_between_code_block_and_heading(tokens):
    return [
        line
        for index, line in block_indexes_directly_before_headings(tokens)
        if tokens[index].type in ("fence", "code_block")
    ]


@rule
def require_blank_line_between_blockquote_and_heading(tokens):
    return [
        line
        for index, line in block_indexes_directly_before_headings(tokens)
        if tokens[index].type == "blockquote_open"
    ]


@rule
def require_blank_line_between_horizontal_rule_and_heading(tokens):
    return [
        line
        for index, line in block_indexes_directly_before_headings(tokens)
        if tokens[index].type == "hr"
    ]


@rule
def require_blank_line_between_html_block_and_heading(tokens):
    return [
        line
        for index, line in block_indexes_directly_before_headings(tokens)
        if tokens[index].type == "html_block"
    ]


@rule
def require_blank_line_between_list_and_code_block(tokens):
    return [
        line
        for index, line in block_indexes_directly_before(
            tokens, ("fence", "code_block")
        )
        if tokens[index].type in ("bullet_list_open", "ordered_list_open")
    ]


@rule
def require_blank_line_between_code_block_and_list(tokens):
    return [
        line
        for index, line in block_indexes_directly_before(
            tokens, ("bullet_list_open", "ordered_list_open")
        )
        if tokens[index].type in ("fence", "code_block")
    ]


@rule
def require_blank_line_between_paragraph_and_code_block(tokens):
    return [
        line
        for index, line in block_indexes_directly_before(
            tokens, ("fence", "code_block")
        )
        if tokens[index].type == "paragraph_open"
        and not is_image_paragraph(tokens, index)
    ]


def parse_arguments(arguments):
    parser = argparse.ArgumentParser(prog="check-markdown.py", allow_abbrev=False)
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
