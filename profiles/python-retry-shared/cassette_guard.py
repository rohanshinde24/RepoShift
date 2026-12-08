"""Verify the frozen gzip responses and the VCR filter used to replay them."""

import argparse
import gzip
import hashlib
import json
import zlib
from copy import deepcopy
from io import BytesIO
from pathlib import Path

CASSETTE_DIRECTORY = Path("tests/cassettes")
MAX_CASSETTES = 256
MAX_INTERACTIONS = 4096
MAX_CASSETTE_BYTES = 8 * 1024 * 1024
MAX_COMPRESSED_BYTES = 8 * 1024 * 1024
MAX_DECODED_BYTES = 4 * 1024 * 1024
MAX_INVENTORY_BYTES = 8 * 1024 * 1024


def _canonical_json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def _read_bounded(path, limit, label):
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"{label}: file size exceeds {limit} bytes")
    return data


def _load_yaml(data):
    import yaml

    try:
        return yaml.safe_load(data)
    except yaml.YAMLError:
        raise ValueError("Invalid cassette YAML") from None


def _cassette_paths(root):
    directory = root / CASSETTE_DIRECTORY
    if not directory.is_dir() or directory.resolve() != directory:
        raise ValueError("Expected a cassette directory within the repository")
    paths = []
    for path in directory.rglob("*.yaml"):
        relative = path.relative_to(root).as_posix()
        if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(directory):
            raise ValueError(f"{relative}: expected a regular cassette file")
        paths.append(path)
        if len(paths) > MAX_CASSETTES:
            raise ValueError(f"Cassette count exceeds {MAX_CASSETTES}")
    return sorted(paths)


def _headers(response, label):
    if not isinstance(response, dict) or not isinstance(response.get("headers"), dict):
        raise ValueError(f"{label}: expected a response with headers")
    normalized = {}
    for name, values in response["headers"].items():
        if (
            not isinstance(name, str)
            or not isinstance(values, list)
            or any(not isinstance(value, str) for value in values)
        ):
            raise ValueError(f"{label}: expected text header names and value lists")
        name = name.lower()
        if name in normalized:
            raise ValueError(f"{label}: duplicate case-insensitive header name")
        normalized[name] = values.copy()
    return normalized


def _body(response, label):
    body = response.get("body")
    if not isinstance(body, dict) or not isinstance(body.get("string"), bytes):
        raise ValueError(f"{label}: expected a binary response body")
    return body["string"]


def _strict_gzip(raw, label):
    if len(raw) > MAX_COMPRESSED_BYTES:
        raise ValueError(f"{label}: compressed body exceeds {MAX_COMPRESSED_BYTES} bytes")
    if not raw.startswith(b"\x1f\x8b"):
        raise ValueError(f"{label}: gzip header does not match the encoded body")
    try:
        with gzip.GzipFile(fileobj=BytesIO(raw)) as stream:
            body = stream.read(MAX_DECODED_BYTES + 1)
    except (OSError, EOFError, zlib.error):
        raise ValueError(f"{label}: invalid or incomplete gzip body") from None
    if len(body) > MAX_DECODED_BYTES:
        raise ValueError(f"{label}: decoded body exceeds {MAX_DECODED_BYTES} bytes")
    return body


def _check_replay(response, headers, body, label):
    actual_headers = _headers(response, label)
    if _body(response, label) != body:
        raise ValueError(f"{label}: VCR replay body differs from the decoded gzip bytes")
    if actual_headers != headers:
        raise ValueError(f"{label}: VCR changed an unexpected replay header or length")


def _response_record(interaction, relative, index, decoder):
    label = f"{relative} interaction {index}"
    if not isinstance(interaction, dict):
        raise ValueError(f"{label}: invalid cassette interaction")
    response = interaction.get("response")
    headers = _headers(response, label)
    encodings = headers.get("content-encoding", [])
    encodings_lower = {token.strip().lower() for value in encodings for token in value.split(",")}
    if "gzip" not in encodings_lower:
        return None
    if encodings != ["gzip"]:
        raise ValueError(f"{label}: expected a single gzip content encoding for VCR replay")

    raw = _body(response, label)
    body = _strict_gzip(raw, label)
    header_sha = _sha256(_canonical_json(response["headers"]))
    del headers["content-encoding"]
    headers["content-length"] = [str(len(body))]

    replay = decoder(deepcopy(response))
    _check_replay(replay, headers, body, label)
    _check_replay(decoder(deepcopy(replay)), headers, body, f"{label} repeated replay filter")
    return {
        "path": relative,
        "interactionIndex": index,
        "rawBodySha256": _sha256(raw),
        "decodedSha256": _sha256(body),
        "decodedBytes": len(body),
        "originalHeadersSha256": header_sha,
    }


def capture(root, *, load_yaml=_load_yaml, decode_response=None):
    """Return a record for every audited gzip response in the original test cassettes."""
    if decode_response is None:
        from vcr.filters import decode_response

    root = Path(root).resolve(strict=True)
    responses = []
    interaction_count = 0
    for path in _cassette_paths(root):
        relative = path.relative_to(root).as_posix()
        entries = _read_bounded(path, MAX_CASSETTE_BYTES, relative)
        try:
            document = load_yaml(entries)
        except ValueError as error:
            raise ValueError(f"{relative}: {error}") from None
        if not isinstance(document, dict) or not isinstance(document.get("interactions"), list):
            raise ValueError(f"{relative}: expected a list of cassette interactions")
        interactions = document["interactions"]
        interaction_count += len(interactions)
        if interaction_count > MAX_INTERACTIONS:
            raise ValueError(f"Interaction count exceeds {MAX_INTERACTIONS}")
        for index, interaction in enumerate(interactions):
            record = _response_record(interaction, relative, index, decode_response)
            if record is not None:
                responses.append(record)
    if not responses:
        raise ValueError("No gzip cassette responses were audited")
    return {"schema": 1, "responses": responses}


def _unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate object key in the frozen cassette inventory")
    return result


def verify(root, inventory_path, *, load_yaml=_load_yaml, decode_response=None):
    """Check the original responses against an exact, trusted inventory."""
    data = _read_bounded(Path(inventory_path), MAX_INVENTORY_BYTES, "Frozen cassette inventory")
    expected = json.loads(data, object_pairs_hook=_unique_object)
    actual = capture(root, load_yaml=load_yaml, decode_response=decode_response)
    if _canonical_json(actual) != _canonical_json(expected):
        raise ValueError("Gzip cassette responses differ from the frozen inventory")
    return actual


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("--create-inventory", action="store_true")
    args = parser.parse_args()
    if args.create_inventory:
        result = capture(args.root)
        with args.inventory.open("x", encoding="utf-8") as stream:
            stream.write(json.dumps(result, indent=2, sort_keys=True) + "\n")
    else:
        result = verify(args.root, args.inventory)
    print(f"Audited {len(result['responses'])} gzip cassette responses")


if __name__ == "__main__":
    main()
