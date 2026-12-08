"""Source coordinates returned by usage discovery are directly readable."""

import pytest

from reposhift.core import digest
from reposhift.investigation import RepositorySession
from reposhift.python_retry import analyze

PATH = "src/http_client.py"
IMPORT = "from urllib3.util.retry import Retry"


@pytest.mark.parametrize(
    "source,lines",
    [
        (IMPORT + "\n#" + "é" * 2000 + "\npolicy = Retry(method_whitelist={'GET'})", [3]),
        (
            f"\ufeff{IMPORT}\r\n"
            "# café 🌿\r\n"
            "policy = Retry(\r\n"
            "    method_whitelist=Retry.DEFAULT_METHOD_WHITELIST\r\n"
            ")\r\n",
            [4, 4],
        ),
        (f'{IMPORT}\nlabel = "one\u2028two"; policy = Retry(method_whitelist={{"GET"}})\n', [3]),
    ],
    ids=["long-multibyte-prefix", "bom-crlf-two-matches", "read-source-unicode-line-boundaries"],
)
def test_usage_keeps_byte_spans_and_provides_readable_line_ranges(tmp_path, source, lines):
    raw = source.encode()
    path = tmp_path / PATH
    path.parent.mkdir()
    path.write_bytes(raw)
    session = RepositorySession(tmp_path)
    expected = analyze({PATH: source}, [PATH])["occurrences"]

    receipt = session.execute("find_dependency_usages", {"dependency": "urllib3", "symbol": "Retry"})
    data = receipt["data"]
    assert data["status"] == "supported" and data["analyzedFiles"] == 1
    assert data["paths"] == [PATH] and data["legacyCount"] == len(lines)
    assert data["byteOffsetUnit"] == "utf8-bytes" and data["lineRangeUnit"] == "one-based-inclusive"
    assert receipt["sourceSnapshot"] == session.source_snapshot
    found = data["occurrences"]
    assert [item["startLine"] for item in found] == lines
    assert [item["endLine"] for item in found] == lines

    for occurrence, original in zip(found, expected, strict=True):
        assert {key: occurrence[key] for key in original} == original
        assert raw[occurrence["start"] : occurrence["end"]].decode() == occurrence["name"]
        exact = session.execute(
            "read_source",
            {
                "path": occurrence["path"],
                "startLine": occurrence["startLine"],
                "endLine": occurrence["endLine"],
            },
        )
        assert exact["sourceSnapshot"] == receipt["sourceSnapshot"]
        assert exact["data"]["sha256"] == digest(raw)
        assert occurrence["name"] in exact["data"]["text"]
