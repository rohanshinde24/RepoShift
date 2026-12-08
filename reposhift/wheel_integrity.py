"""Pure wheel integrity reader, shared with the frozen Retry verification protocol.

The historical profile retains its frozen copy. Both readers run the same
adversarial conformance cases; new plan execution uses this importable module.
"""

import csv
import hashlib
import io
import stat
import zipfile
from base64 import urlsafe_b64encode
from email.parser import BytesParser
from pathlib import PurePosixPath


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _record_rows(raw, record_name):
    rows = {}
    try:
        for row in csv.reader(io.StringIO(raw.decode("utf-8"), newline=""), strict=True):
            if len(row) != 3 or not row[0] or row[0] in rows:
                raise ValueError("Malformed or duplicate wheel RECORD row")
            rows[row[0]] = row[1:]
    except (csv.Error, UnicodeError) as exc:
        raise ValueError("Malformed wheel RECORD") from exc
    if rows.pop(record_name, None) != ["", ""]:
        raise ValueError("Malformed wheel RECORD self entry")
    return rows


def _require_record_hash(name, raw, row):
    encoded, size = row
    algorithm, separator, checksum = encoded.partition("=")
    try:
        fingerprint = hashlib.new(algorithm, raw)
    except ValueError as exc:
        raise ValueError(f"Malformed wheel RECORD hash for {name}") from exc
    if (
        not separator
        or fingerprint.digest_size < 32
        or checksum != urlsafe_b64encode(fingerprint.digest()).rstrip(b"=").decode("ascii")
        or (size and size != str(len(raw)))
    ):
        raise ValueError(f"Wheel RECORD does not match archive content for {name}")


def wheel_receipt(wheel):
    """Hash every payload entry, omitting only the distribution's validated RECORD."""
    with zipfile.ZipFile(wheel) as archive:
        members = archive.infolist()
        names = {member.filename for member in members}
        if len(members) != len(names):
            raise ValueError("Duplicate wheel entries")
        for member in members:
            name = member.filename.removesuffix("/")
            path = PurePosixPath(name)
            if (
                member.filename != member.orig_filename
                or not name
                or name == "."
                or "\\" in name
                or path.is_absolute()
                or path.as_posix() != name
                or ".." in path.parts
            ):
                raise ValueError("Malformed wheel entry path")
        metadata_names = [
            name for name in names if name.count("/") == 1 and name.endswith(".dist-info/METADATA")
        ]
        if len(metadata_names) != 1:
            raise ValueError("Missing unique wheel metadata")
        metadata_name = metadata_names[0]
        record_name = metadata_name.removesuffix("METADATA") + "RECORD"
        if record_name not in names:
            raise ValueError("Missing distribution wheel RECORD")
        for name in (metadata_name, record_name):
            member = archive.getinfo(name)
            mode = stat.S_IFMT(member.external_attr >> 16) if member.create_system == 3 else 0
            if mode not in {0, stat.S_IFREG} or any(path.startswith(name + "/") for path in names):
                raise ValueError("Malformed distribution wheel METADATA or RECORD entry")
        rows = _record_rows(archive.read(record_name), record_name)
        payload = [member for member in members if not member.is_dir() and member.filename != record_name]
        signatures = {record_name + ".jws", record_name + ".p7s"}
        if rows.keys() != {member.filename for member in payload} - signatures:
            raise ValueError("Wheel RECORD does not match archive membership")
        files = {}
        raw = archive.read(metadata_name)
        for member in payload:
            content = raw if member.filename == metadata_name else archive.read(member)
            if member.filename in rows:
                _require_record_hash(member.filename, content, rows[member.filename])
            files[member.filename] = sha(content)
    metadata = BytesParser().parsebytes(raw)
    if (
        metadata.defects
        or any(
            len(values := metadata.get_all(field, [])) != 1 or not values[0].strip()
            for field in ("Metadata-Version", "Name", "Version")
        )
        or len(metadata.get_all("Requires-Python", [])) > 1
    ):
        raise ValueError("Malformed or duplicate wheel distribution metadata")
    protected, skipping, headers = [], False, True
    for line in raw.splitlines(keepends=True):
        if headers and line.strip() == b"":
            headers, skipping = False, False
        if headers and line.lower().startswith(b"requires-dist:"):
            skipping = True
            continue
        if headers and skipping and line.startswith((b" ", b"\t")):
            continue
        skipping = False
        protected.append(line)
    return {
        "kind": "python-source-build-v1",
        "wheelFiles": files,
        "metadata": {
            "name": metadata["Name"],
            "version": metadata["Version"],
            "requiresPython": metadata["Requires-Python"],
            "requiresDist": sorted(metadata.get_all("Requires-Dist", [])),
            "protectedMetadataSha256": sha(b"".join(protected)),
        },
    }
