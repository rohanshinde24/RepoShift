# Live planned execution validation

This record separates canonical migration delivery from a controlled live repair
experiment on a known development repository. It is not a benchmark.

The [verified draft PR](https://github.com/rohanshinde24/reposhift-ci-release-demo/pull/1)
uses the deterministic canonical patch with zero repairs. Independent remote
readback matched both complete 36-file trees, modes, blob hashes, base/head commits,
and the two reviewed changes. The eight original tests passed in the original
environment and both candidate environments. See [summary.json](summary.json) and
[delivery-readback.json](delivery-readback.json).

The repair control copied a verified candidate, restored its frozen original
owned source (deprecated Retry APIs), and kept the canonical dependency change.
The real target sandbox had to fail at that API before inference. The model saw
only the faulty owned source and the actual diagnostic, plus runtime-observed
library API facts in the last two requests. No expected patch was supplied.

All four local `qwen2.5-coder:7b` development requests are retained:

| Request | Context and implementation | Outcome |
| --- | --- | --- |
| 1 | Source and exception | Invented `DEFAULT_HTTP_METHODS`; baseline rejected it |
| 2 | Previous faulty proposal and its exception | Invented `DEFAULT_METHODS`; baseline rejected it |
| 3 | Installed API observations added | Transport timeout; usage unknown |
| 4 | Same observations, streaming transport | Used a valid constant but left `method_whitelist`; target rejected it |

The three completed responses reported 1,535 tokens combined. The timeout's token
usage is unknown. No paid inference or new planning request was made. Code changed
between these development requests, so they are not independent trials or a
measurement of general repair performance. None produced a fully verified repair.
The canonical migration and draft delivery use zero repair requests.

Each request directory contains its actual input, request, available raw response,
model identity, proposal when present, failing sandbox receipt and summary. Missing
response/proposal files for the timeout are intentional. The third and fourth
requests reference a canonical execution used only as their fixture source;
publication requires a separate execution bound to the final implementation.

The summaries label component controls explicitly. They do not establish canonical
end-to-end self-repair. A completed original test run alone is insufficient:
installed Retry behavior checks caught the fourth proposal's incompatible API.
Upstream source attribution: `nurupo/ci-release-publisher` at commit
`005ec2d350166085057ca9ed2a423cb0915847bd`, MIT license in `LICENSE.upstream`.
