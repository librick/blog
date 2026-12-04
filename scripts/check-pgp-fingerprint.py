#!/usr/bin/env python3

import argparse
import base64
import binascii
import hashlib
import re
import sys

ARMOR_BEGIN = "-----BEGIN PGP PUBLIC KEY BLOCK-----"
ARMOR_END = "-----END PGP PUBLIC KEY BLOCK-----"
PUBLIC_KEY_TAG = 6
SUPPORTED_KEY_VERSION = 4
CONFIG_PATTERN = re.compile(
    r'^[ \t]+pgp_fingerprint: "([0-9A-Fa-f]+)"[ \t]*$', re.MULTILINE
)


class CheckError(Exception):
    pass


def read_text(file_path):
    try:
        with open(file_path, "rb") as file:
            return file.read().decode("utf-8")
    except OSError:
        raise CheckError(f"failed to read file: {file_path}")
    except UnicodeDecodeError:
        raise CheckError(f"file is not valid utf-8: {file_path}")


def dearmor(text):
    lines = [line.rstrip("\r") for line in text.split("\n")]
    if ARMOR_BEGIN not in lines or ARMOR_END not in lines:
        raise CheckError("key file is not an armored public key block")
    block = lines[lines.index(ARMOR_BEGIN) + 1 : lines.index(ARMOR_END)]
    if "" not in block:
        raise CheckError("key file has no blank line after the armor headers")
    body = block[block.index("") + 1 :]
    encoded = "".join(line for line in body if not line.startswith("="))
    try:
        return base64.b64decode(encoded, validate=True)
    except binascii.Error:
        raise CheckError("key file is not valid base64")


def read_first_packet(data):
    if len(data) < 2 or not data[0] & 0x80:
        raise CheckError("key file does not start with an OpenPGP packet")
    if data[0] & 0x40:
        tag = data[0] & 0x3F
        first = data[1]
        if first < 192:
            length, offset = first, 2
        elif first < 224:
            if len(data) < 3:
                raise CheckError("key file is truncated")
            length, offset = ((first - 192) << 8) + data[2] + 192, 3
        elif first == 255:
            length, offset = int.from_bytes(data[2:6], "big"), 6
        else:
            raise CheckError("unsupported key: partial packet length")
    else:
        tag = (data[0] >> 2) & 0x0F
        length_type = data[0] & 0x03
        if length_type == 3:
            raise CheckError("unsupported key: indeterminate packet length")
        size = (1, 2, 4)[length_type]
        length, offset = int.from_bytes(data[1 : 1 + size], "big"), 1 + size
    body = data[offset : offset + length]
    if len(body) != length or length == 0:
        raise CheckError("key file is truncated")
    return tag, body


def key_fingerprint(text):
    tag, body = read_first_packet(dearmor(text))
    if tag != PUBLIC_KEY_TAG:
        raise CheckError("unsupported key: first packet is not a public key")
    if body[0] != SUPPORTED_KEY_VERSION:
        raise CheckError(f"unsupported key: version {body[0]} is not version 4")
    if len(body) > 0xFFFF:
        raise CheckError("unsupported key: public key packet is too long")
    prefix = b"\x99" + len(body).to_bytes(2, "big")
    return hashlib.sha1(prefix + body).hexdigest()


def config_fingerprint(text):
    matches = CONFIG_PATTERN.findall(text)
    if len(matches) != 1:
        raise CheckError(
            f"expected exactly one pgp_fingerprint in config, found {len(matches)}"
        )
    return matches[0].lower()


def parse_arguments(arguments):
    parser = argparse.ArgumentParser(
        prog="check-pgp-fingerprint.py", allow_abbrev=False
    )
    parser.add_argument("--key-path", required=True)
    parser.add_argument("--config-path", required=True)
    return parser.parse_args(arguments)


def main(arguments):
    options = parse_arguments(arguments)
    try:
        from_key = key_fingerprint(read_text(options.key_path))
        from_config = config_fingerprint(read_text(options.config_path))
    except CheckError as error:
        sys.stderr.write(f"{error}\n")
        return 2
    if from_key == from_config:
        return 0
    sys.stdout.write(
        f"{options.config_path}: pgp_fingerprint does not match {options.key_path}\n"
        f"  config: {from_config}\n"
        f"  key:    {from_key}\n"
    )
    return 1


if __name__ == "__main__":
    try:
        status = main(sys.argv[1:])
    except Exception as error:
        sys.stderr.write(f"unexpected error: {error!r}\n")
        status = 2
    sys.exit(status)
