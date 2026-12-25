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


def adjacent_block_indexes(tokens):
    last_index_at_level = {}
    last_line = None
    for index, token in enumerate(tokens):
        if token.type != "inline" and token.nesting >= 0:
            previous_index = last_index_at_level.get(token.level)
            parent_index = last_index_at_level.get(token.level - 1)
            in_list_item = (
                parent_index is not None
                and tokens[parent_index].type == "list_item_open"
            )
            if (
                previous_index is not None
                and not in_list_item
                and token.map
                and last_line == token.map[0]
            ):
                yield previous_index, index
            last_index_at_level[token.level] = index
        if token.nesting != 0:
            for level in [
                level for level in last_index_at_level if level > token.level
            ]:
                del last_index_at_level[level]
        if token.map:
            last_line = token.map[1]


def lines_without_blank_line_between(tokens, is_first, is_second):
    return [
        first_line(tokens[second])
        for first, second in adjacent_block_indexes(tokens)
        if is_first(tokens, first) and is_second(tokens, second)
    ]


def has_type(*types):
    def predicate(tokens, index):
        return tokens[index].type in types

    return predicate


is_heading = has_type("heading_open")
is_list = has_type("bullet_list_open", "ordered_list_open")
is_table = has_type("table_open")
is_code_block = has_type("fence", "code_block")
is_blockquote = has_type("blockquote_open")
is_horizontal_rule = has_type("hr")
is_html_block = has_type("html_block")


def is_image_paragraph(tokens, index):
    if tokens[index].type != "paragraph_open":
        return False
    children = tokens[index + 1].children
    return any(child.type == "image" for child in children) and all(
        child.type in ("image", "softbreak")
        or (child.type == "text" and not child.content.strip())
        for child in children
    )


def is_text_paragraph(tokens, index):
    return tokens[index].type == "paragraph_open" and not is_image_paragraph(
        tokens, index
    )


@rule
def require_blank_line_between_heading_and_paragraph(tokens):
    return lines_without_blank_line_between(tokens, is_heading, is_text_paragraph)


@rule
def require_blank_line_between_heading_and_list(tokens):
    return lines_without_blank_line_between(tokens, is_heading, is_list)


@rule
def require_blank_line_between_heading_and_heading(tokens):
    return lines_without_blank_line_between(tokens, is_heading, is_heading)


@rule
def require_blank_line_between_heading_and_table(tokens):
    return lines_without_blank_line_between(tokens, is_heading, is_table)


@rule
def require_blank_line_between_heading_and_code_block(tokens):
    return lines_without_blank_line_between(tokens, is_heading, is_code_block)


@rule
def require_blank_line_between_heading_and_blockquote(tokens):
    return lines_without_blank_line_between(tokens, is_heading, is_blockquote)


@rule
def require_blank_line_between_heading_and_image(tokens):
    return lines_without_blank_line_between(tokens, is_heading, is_image_paragraph)


@rule
def require_blank_line_between_heading_and_horizontal_rule(tokens):
    return lines_without_blank_line_between(tokens, is_heading, is_horizontal_rule)


@rule
def require_blank_line_between_heading_and_html_block(tokens):
    return lines_without_blank_line_between(tokens, is_heading, is_html_block)


@rule
def require_blank_line_between_paragraph_and_heading(tokens):
    return lines_without_blank_line_between(tokens, is_text_paragraph, is_heading)


@rule
def require_blank_line_between_image_and_heading(tokens):
    return lines_without_blank_line_between(tokens, is_image_paragraph, is_heading)


@rule
def require_blank_line_between_list_and_heading(tokens):
    return lines_without_blank_line_between(tokens, is_list, is_heading)


@rule
def require_blank_line_between_table_and_heading(tokens):
    return lines_without_blank_line_between(tokens, is_table, is_heading)


@rule
def require_blank_line_between_code_block_and_heading(tokens):
    return lines_without_blank_line_between(tokens, is_code_block, is_heading)


@rule
def require_blank_line_between_blockquote_and_heading(tokens):
    return lines_without_blank_line_between(tokens, is_blockquote, is_heading)


@rule
def require_blank_line_between_horizontal_rule_and_heading(tokens):
    return lines_without_blank_line_between(tokens, is_horizontal_rule, is_heading)


@rule
def require_blank_line_between_html_block_and_heading(tokens):
    return lines_without_blank_line_between(tokens, is_html_block, is_heading)


@rule
def require_blank_line_between_list_and_code_block(tokens):
    return lines_without_blank_line_between(tokens, is_list, is_code_block)


@rule
def require_blank_line_between_code_block_and_list(tokens):
    return lines_without_blank_line_between(tokens, is_code_block, is_list)


@rule
def require_blank_line_between_paragraph_and_code_block(tokens):
    return lines_without_blank_line_between(tokens, is_text_paragraph, is_code_block)


@rule
def require_blank_line_between_code_block_and_paragraph(tokens):
    return lines_without_blank_line_between(tokens, is_code_block, is_text_paragraph)


@rule
def require_blank_line_between_list_and_paragraph(tokens):
    return lines_without_blank_line_between(tokens, is_list, is_text_paragraph)


@rule
def require_blank_line_between_paragraph_and_list(tokens):
    return lines_without_blank_line_between(tokens, is_text_paragraph, is_list)


@rule
def require_blank_line_between_list_and_blockquote(tokens):
    return lines_without_blank_line_between(tokens, is_list, is_blockquote)


@rule
def require_blank_line_between_blockquote_and_list(tokens):
    return lines_without_blank_line_between(tokens, is_blockquote, is_list)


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
