#!/usr/bin/env python3

import argparse
import datetime
import os
import re
import sys
import urllib.parse
from dataclasses import dataclass
from typing import Optional

DELIMITER = "---"
FIRST_LINE = 1
SUPPORTED_KEYS = (
    "title",
    "date",
    "description",
    "tags",
    "imageCredit",
    "ShowToc",
    "draft",
)

KEY_PATTERN = re.compile(r"([A-Za-z_][A-Za-z0-9_-]*)([ \t]*):(.*)")
DOUBLE_QUOTED_PATTERN = re.compile(r'"(?:[^"\\]|\\.)*"')
ESCAPE_PATTERN = re.compile(r"\\(.)")
DATE_PATTERN = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})")
LEAD_IMAGE_PATTERN = re.compile(r"!\[[^\]]*\]\(([^)\s]+)")
STANDALONE_IMAGE_PATTERN = re.compile(
    r"!\[[^\]]*\]\([^)\s]+(?:\s+(?:\"[^\"]*\"|'[^']*'|\([^)]*\)))?\s*\)[ \t]*(?:\n[ \t]*\n|\n?$)"
)
LEAD_IMAGE_EXTENSIONS = (".jpeg", ".jpg", ".png")

TITLE_WORD_PUNCTUATION = ",;:!?()[]\"'“”‘’"
CHICAGO_LOWERCASE_WORDS = (
    "a",
    "amid",
    "amidst",
    "among",
    "amongst",
    "an",
    "and",
    "as",
    "at",
    "atop",
    "beneath",
    "beside",
    "between",
    "beyond",
    "but",
    "despite",
    "during",
    "except",
    "for",
    "from",
    "into",
    "nor",
    "of",
    "onto",
    "or",
    "per",
    "the",
    "to",
    "toward",
    "towards",
    "unto",
    "upon",
    "versus",
    "via",
    "vs",
    "with",
    "within",
    "without",
)
CHICAGO_AMBIGUOUS_WORDS = (
    "about",
    "above",
    "across",
    "after",
    "along",
    "around",
    "before",
    "behind",
    "below",
    "besides",
    "by",
    "down",
    "following",
    "in",
    "inside",
    "like",
    "near",
    "off",
    "on",
    "opposite",
    "out",
    "outside",
    "over",
    "past",
    "plus",
    "round",
    "since",
    "through",
    "throughout",
    "till",
    "under",
    "underneath",
    "unlike",
    "until",
    "up",
    "worth",
)
TITLE_CASE_DECISIONS = (
    "Injection in",
    "Locked Out",
)

RULES = []


@dataclass(frozen=True)
class Entry:
    line_number: int
    text: str
    key: Optional[str]
    text_before_colon: Optional[str]
    text_after_colon: Optional[str]

    @property
    def value(self):
        return self.text_after_colon.strip()


@dataclass(frozen=True)
class Frontmatter:
    has_block: bool
    entries: tuple
    body: str


@dataclass(frozen=True)
class TitleWord:
    text: str
    is_first: bool
    is_last: bool
    follows_colon: bool
    previous_text: Optional[str]

    @property
    def is_edge(self):
        return self.is_first or self.is_last or self.follows_colon


def rule(function):
    RULES.append(function)
    return function


def read_entry(line_number, text):
    match = KEY_PATTERN.fullmatch(text)
    if match is None:
        return Entry(line_number, text, None, None, None)
    return Entry(line_number, text, match.group(1), match.group(2), match.group(3))


def read_frontmatter(text):
    lines = text.split("\n")
    if lines[0] != DELIMITER or DELIMITER not in lines[1:]:
        return Frontmatter(False, (), text)
    closing_index = lines.index(DELIMITER, 1)
    entries = tuple(
        read_entry(index + 1, lines[index]) for index in range(1, closing_index)
    )
    return Frontmatter(True, entries, "\n".join(lines[closing_index + 1 :]))


def entries_with_key(frontmatter, key):
    return [entry for entry in frontmatter.entries if entry.key == key]


def keyed_entries(frontmatter):
    return [entry for entry in frontmatter.entries if entry.key is not None]


def lines_where_key_is_missing(frontmatter, key):
    if not frontmatter.has_block or entries_with_key(frontmatter, key):
        return []
    return [FIRST_LINE]


def lines_where_value(frontmatter, key, is_violation):
    return [
        entry.line_number
        for entry in entries_with_key(frontmatter, key)
        if is_violation(entry.value)
    ]


def is_double_quoted(value):
    return DOUBLE_QUOTED_PATTERN.fullmatch(value) is not None


def is_quoted(value):
    return value[:1] in ('"', "'") or value[-1:] in ('"', "'")


def without_double_quotes(value):
    if is_double_quoted(value):
        return value[1:-1]
    return value


def lines_where_text(frontmatter, key, is_violation):
    return lines_where_value(
        frontmatter, key, lambda value: is_violation(without_double_quotes(value))
    )


def lines_where_double_quoted_text(frontmatter, key, is_violation):
    return lines_where_value(
        frontmatter,
        key,
        lambda value: is_double_quoted(value) and is_violation(value[1:-1]),
    )


def has_leading_whitespace(text):
    return text[:1].isspace()


def has_trailing_whitespace(text):
    return text[-1:].isspace()


def has_lead_image(body):
    match = LEAD_IMAGE_PATTERN.match(body.strip())
    if match is None:
        return False
    url = urllib.parse.urlsplit(match.group(1))
    if url.scheme or url.netloc or url.query or url.fragment:
        return False
    return url.path.lower().endswith(LEAD_IMAGE_EXTENSIONS)


def has_standalone_first_block_image(body):
    return STANDALONE_IMAGE_PATTERN.match(body.strip()) is not None


def lines_where_image_credit_and(frontmatter, is_violation):
    if not is_violation(frontmatter.body):
        return []
    return [entry.line_number for entry in entries_with_key(frontmatter, "imageCredit")]


def has_escape_other_than(text, allowed_characters):
    return any(
        match.group(1) not in allowed_characters
        for match in ESCAPE_PATTERN.finditer(text)
    )


def date_match(value):
    return DATE_PATTERN.fullmatch(value.strip("\"'"))


def is_calendar_date(match):
    try:
        datetime.date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    except ValueError:
        return False
    return True


def is_inline_list(value):
    return len(value) >= 2 and value.startswith("[") and value.endswith("]")


def split_inline_list(text):
    if text.strip() == "":
        return []
    segments = []
    current = ""
    in_quotes = False
    escaped = False
    for character in text:
        if escaped:
            escaped = False
        elif character == "\\" and in_quotes:
            escaped = True
        elif character == '"':
            in_quotes = not in_quotes
        elif character == "," and not in_quotes:
            segments.append(current)
            current = ""
            continue
        current += character
    segments.append(current)
    return segments


def lines_where_tags_segments(frontmatter, is_violation):
    return lines_where_value(
        frontmatter,
        "tags",
        lambda value: (
            is_inline_list(value) and is_violation(split_inline_list(value[1:-1]))
        ),
    )


def lines_where_tags_items(frontmatter, is_violation):
    return lines_where_tags_segments(
        frontmatter,
        lambda segments: is_violation([segment.strip() for segment in segments]),
    )


def lines_where_any_tags_item_text(frontmatter, is_violation):
    return lines_where_tags_items(
        frontmatter,
        lambda items: any(is_violation(without_double_quotes(item)) for item in items),
    )


def is_blank(text):
    return text.strip() == ""


def is_comment(text):
    return text.lstrip().startswith("#")


def leading_whitespace(text):
    return text[: len(text) - len(text.lstrip())]


def comparable(text):
    return text.lower().removesuffix(".")


def title_words(text):
    tokens = text.split(" ")
    return [
        TitleWord(
            token.strip(TITLE_WORD_PUNCTUATION),
            index == 0,
            index == len(tokens) - 1,
            index > 0 and tokens[index - 1].endswith(":"),
            tokens[index - 1].strip(TITLE_WORD_PUNCTUATION) if index else None,
        )
        for index, token in enumerate(tokens)
    ]


def is_kept_as_written(word):
    return (
        word == ""
        or not word[0].isalpha()
        or any(character.isdigit() or character == "." for character in word)
        or any(
            character.isupper() for part in word.split("-") for character in part[1:]
        )
    )


def is_lowercase_chicago_word(word):
    return not is_kept_as_written(word.text) and not word.text[0].isupper()


def is_mid_title_word_in(word, word_list):
    return not word.is_edge and word.text.lower() in word_list


def has_lowercase_chicago_major_word(text):
    return any(
        is_lowercase_chicago_word(word)
        and word.text.lower() not in CHICAGO_LOWERCASE_WORDS + CHICAGO_AMBIGUOUS_WORDS
        for word in title_words(text)
    )


def has_lowercase_chicago_first_word(text):
    return any(
        word.is_first and is_lowercase_chicago_word(word) for word in title_words(text)
    )


def has_lowercase_chicago_last_word(text):
    return any(
        word.is_last and is_lowercase_chicago_word(word) for word in title_words(text)
    )


def has_lowercase_chicago_word_after_colon(text):
    return any(
        word.follows_colon and is_lowercase_chicago_word(word)
        for word in title_words(text)
    )


def has_capitalized_chicago_minor_word(text):
    return any(
        not is_kept_as_written(word.text)
        and is_mid_title_word_in(word, CHICAGO_LOWERCASE_WORDS)
        and word.text != word.text.lower()
        for word in title_words(text)
    )


def has_unreviewed_chicago_ambiguous_word(text):
    return any(
        not is_kept_as_written(word.text)
        and is_mid_title_word_in(word, CHICAGO_AMBIGUOUS_WORDS)
        and f"{word.previous_text} {word.text}" not in TITLE_CASE_DECISIONS
        for word in title_words(text)
    )


def has_unreviewed_chicago_hyphenated_word(text):
    return any(
        not is_kept_as_written(word.text)
        and "-" in word.text
        and word.text not in TITLE_CASE_DECISIONS
        for word in title_words(text)
    )


@rule
def require_frontmatter_block(frontmatter):
    if frontmatter.has_block:
        return []
    return [FIRST_LINE]


@rule
def require_keys_are_unique(frontmatter):
    seen_keys = set()
    lines = []
    for entry in keyed_entries(frontmatter):
        if entry.key in seen_keys:
            lines.append(entry.line_number)
        seen_keys.add(entry.key)
    return lines


@rule
def require_title(frontmatter):
    return lines_where_key_is_missing(frontmatter, "title")


@rule
def require_title_is_double_quoted(frontmatter):
    return lines_where_value(
        frontmatter, "title", lambda value: not is_double_quoted(value)
    )


@rule
def require_title_is_not_empty(frontmatter):
    return lines_where_text(frontmatter, "title", lambda text: text == "")


@rule
def forbid_title_leading_whitespace(frontmatter):
    return lines_where_text(frontmatter, "title", has_leading_whitespace)


@rule
def forbid_title_trailing_whitespace(frontmatter):
    return lines_where_text(frontmatter, "title", has_trailing_whitespace)


@rule
def forbid_title_ending_with_period(frontmatter):
    return lines_where_text(frontmatter, "title", lambda text: text.endswith("."))


@rule
def forbid_title_ending_with_exclamation_point(frontmatter):
    return lines_where_text(frontmatter, "title", lambda text: text.endswith("!"))


@rule
def forbid_title_ending_with_question_mark(frontmatter):
    return lines_where_text(frontmatter, "title", lambda text: text.endswith("?"))


@rule
def forbid_title_escape_sequences_other_than_quote_and_backslash(frontmatter):
    return lines_where_double_quoted_text(
        frontmatter, "title", lambda text: has_escape_other_than(text, '"\\')
    )


@rule
def require_chicago_title_major_words_capitalized(frontmatter):
    return lines_where_text(frontmatter, "title", has_lowercase_chicago_major_word)


@rule
def require_chicago_title_first_word_capitalized(frontmatter):
    return lines_where_text(frontmatter, "title", has_lowercase_chicago_first_word)


@rule
def require_chicago_title_last_word_capitalized(frontmatter):
    return lines_where_text(frontmatter, "title", has_lowercase_chicago_last_word)


@rule
def require_chicago_title_word_after_colon_capitalized(frontmatter):
    return lines_where_text(
        frontmatter, "title", has_lowercase_chicago_word_after_colon
    )


@rule
def require_chicago_title_minor_words_lowercase(frontmatter):
    return lines_where_text(frontmatter, "title", has_capitalized_chicago_minor_word)


@rule
def require_chicago_title_ambiguous_words_reviewed(frontmatter):
    return lines_where_text(frontmatter, "title", has_unreviewed_chicago_ambiguous_word)


@rule
def require_chicago_title_hyphenated_words_reviewed(frontmatter):
    return lines_where_text(
        frontmatter, "title", has_unreviewed_chicago_hyphenated_word
    )


@rule
def require_date(frontmatter):
    return lines_where_key_is_missing(frontmatter, "date")


@rule
def require_date_is_unquoted(frontmatter):
    return lines_where_value(frontmatter, "date", is_quoted)


@rule
def require_date_is_formatted_as_yyyy_mm_dd(frontmatter):
    return lines_where_value(
        frontmatter, "date", lambda value: date_match(value) is None
    )


@rule
def require_date_is_a_valid_calendar_date(frontmatter):
    return lines_where_value(
        frontmatter,
        "date",
        lambda value: (
            date_match(value) is not None and not is_calendar_date(date_match(value))
        ),
    )


@rule
def require_date_year_is_at_least_1970(frontmatter):
    return lines_where_value(
        frontmatter,
        "date",
        lambda value: (
            date_match(value) is not None and int(date_match(value).group(1)) < 1970
        ),
    )


@rule
def require_description(frontmatter):
    return lines_where_key_is_missing(frontmatter, "description")


@rule
def require_description_is_double_quoted(frontmatter):
    return lines_where_value(
        frontmatter, "description", lambda value: not is_double_quoted(value)
    )


@rule
def require_description_is_not_empty(frontmatter):
    return lines_where_text(frontmatter, "description", lambda text: text == "")


@rule
def forbid_description_leading_whitespace(frontmatter):
    return lines_where_text(frontmatter, "description", has_leading_whitespace)


@rule
def forbid_description_trailing_whitespace(frontmatter):
    return lines_where_text(frontmatter, "description", has_trailing_whitespace)


@rule
def forbid_description_escape_sequences_other_than_quote_and_backslash(frontmatter):
    return lines_where_double_quoted_text(
        frontmatter, "description", lambda text: has_escape_other_than(text, '"\\')
    )


@rule
def forbid_description_matching_title(frontmatter):
    comparable_titles = {
        comparable(without_double_quotes(entry.value))
        for entry in entries_with_key(frontmatter, "title")
    }
    return lines_where_text(
        frontmatter, "description", lambda text: comparable(text) in comparable_titles
    )


@rule
def require_tags(frontmatter):
    return lines_where_key_is_missing(frontmatter, "tags")


@rule
def require_tags_uses_inline_form(frontmatter):
    return lines_where_value(
        frontmatter, "tags", lambda value: not is_inline_list(value)
    )


@rule
def forbid_whitespace_before_tags_commas(frontmatter):
    return lines_where_tags_segments(
        frontmatter,
        lambda segments: any(
            has_trailing_whitespace(segment) for segment in segments[:-1]
        ),
    )


@rule
def require_exactly_one_space_after_tags_commas(frontmatter):
    return lines_where_tags_segments(
        frontmatter,
        lambda segments: any(
            leading_whitespace(segment) != " " for segment in segments[1:]
        ),
    )


@rule
def forbid_padding_after_tags_opening_bracket(frontmatter):
    return lines_where_value(
        frontmatter,
        "tags",
        lambda value: is_inline_list(value) and has_leading_whitespace(value[1:-1]),
    )


@rule
def forbid_padding_before_tags_closing_bracket(frontmatter):
    return lines_where_value(
        frontmatter,
        "tags",
        lambda value: is_inline_list(value) and has_trailing_whitespace(value[1:-1]),
    )


@rule
def require_tags_items_are_double_quoted(frontmatter):
    return lines_where_tags_items(
        frontmatter, lambda items: any(not is_double_quoted(item) for item in items)
    )


@rule
def require_tags_items_are_not_empty(frontmatter):
    return lines_where_any_tags_item_text(frontmatter, lambda text: text == "")


@rule
def forbid_tags_duplicate_items(frontmatter):
    return lines_where_tags_items(
        frontmatter, lambda items: len(set(items)) != len(items)
    )


@rule
def forbid_tags_items_leading_whitespace(frontmatter):
    return lines_where_any_tags_item_text(frontmatter, has_leading_whitespace)


@rule
def forbid_tags_items_trailing_whitespace(frontmatter):
    return lines_where_any_tags_item_text(frontmatter, has_trailing_whitespace)


@rule
def forbid_tags_items_escape_sequences(frontmatter):
    return lines_where_tags_items(
        frontmatter,
        lambda items: any(is_double_quoted(item) and "\\" in item for item in items),
    )


@rule
def require_image_credit_is_double_quoted(frontmatter):
    return lines_where_value(
        frontmatter, "imageCredit", lambda value: not is_double_quoted(value)
    )


@rule
def require_image_credit_is_not_empty(frontmatter):
    return lines_where_text(frontmatter, "imageCredit", lambda text: text == "")


@rule
def forbid_image_credit_leading_whitespace(frontmatter):
    return lines_where_text(frontmatter, "imageCredit", has_leading_whitespace)


@rule
def forbid_image_credit_trailing_whitespace(frontmatter):
    return lines_where_text(frontmatter, "imageCredit", has_trailing_whitespace)


@rule
def forbid_image_credit_escape_sequences_other_than_quote_and_backslash(frontmatter):
    return lines_where_double_quoted_text(
        frontmatter, "imageCredit", lambda text: has_escape_other_than(text, '"\\')
    )


@rule
def forbid_image_credit_without_lead_image(frontmatter):
    return lines_where_image_credit_and(
        frontmatter, lambda body: not has_lead_image(body)
    )


@rule
def forbid_image_credit_when_lead_image_shares_paragraph(frontmatter):
    return lines_where_image_credit_and(
        frontmatter,
        lambda body: has_lead_image(body) and not has_standalone_first_block_image(body),
    )


@rule
def require_draft_is_literal_true(frontmatter):
    return lines_where_value(frontmatter, "draft", lambda value: value != "true")


@rule
def require_showtoc_is_literal_false(frontmatter):
    return lines_where_value(frontmatter, "ShowToc", lambda value: value != "false")


@rule
def forbid_unsupported_keys(frontmatter):
    return [
        entry.line_number
        for entry in keyed_entries(frontmatter)
        if entry.key not in SUPPORTED_KEYS
    ]


@rule
def require_keys_are_in_canonical_order(frontmatter):
    seen_keys = set()
    highest_rank = -1
    lines = []
    for entry in frontmatter.entries:
        if entry.key not in SUPPORTED_KEYS or entry.key in seen_keys:
            continue
        seen_keys.add(entry.key)
        rank = SUPPORTED_KEYS.index(entry.key)
        if rank < highest_rank:
            lines.append(entry.line_number)
        highest_rank = max(highest_rank, rank)
    return lines


@rule
def forbid_blank_lines(frontmatter):
    return [entry.line_number for entry in frontmatter.entries if is_blank(entry.text)]


@rule
def forbid_comment_lines(frontmatter):
    return [
        entry.line_number for entry in frontmatter.entries if entry.text.startswith("#")
    ]


@rule
def forbid_indented_comment_lines(frontmatter):
    return [
        entry.line_number
        for entry in frontmatter.entries
        if is_comment(entry.text) and not entry.text.startswith("#")
    ]


@rule
def forbid_lines_without_a_key(frontmatter):
    return [
        entry.line_number
        for entry in frontmatter.entries
        if entry.key is None and not is_blank(entry.text) and not is_comment(entry.text)
    ]


@rule
def forbid_whitespace_before_colon(frontmatter):
    return [
        entry.line_number
        for entry in keyed_entries(frontmatter)
        if entry.text_before_colon != ""
    ]


@rule
def require_exactly_one_space_after_colon(frontmatter):
    return [
        entry.line_number
        for entry in keyed_entries(frontmatter)
        if entry.value != "" and leading_whitespace(entry.text_after_colon) != " "
    ]


@rule
def forbid_trailing_whitespace_on_lines(frontmatter):
    return [
        entry.line_number
        for entry in frontmatter.entries
        if not is_blank(entry.text) and has_trailing_whitespace(entry.text)
    ]


def parse_arguments(arguments):
    parser = argparse.ArgumentParser(prog="check-frontmatter.py", allow_abbrev=False)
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
    if "\r" in text:
        return None, f"file contains a carriage return: {file_path}"
    return text, None


def find_violations(file_path, text):
    frontmatter = read_frontmatter(text)
    return [
        (line_number, rule_index, f"{file_path}:{line_number}: {function.__name__}")
        for rule_index, function in enumerate(RULES)
        for line_number in function(frontmatter)
    ]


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
        report.extend(line for _, _, line in sorted(find_violations(file_path, text)))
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
