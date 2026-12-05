# Tool-context documentation regression verification

This harness verifies the Spring AI Alibaba documentation repair associated with
[alibaba/spring-ai-alibaba#4893](https://github.com/alibaba/spring-ai-alibaba/issues/4893).
It extracts the actual Java code blocks from this checkout and compiles them
against the published framework dependencies.

The `verify/memory-tool-context` branch adds this harness to the same documentation
tree as commit `b16f7a168e311cafbe018ca78df35de508a2901f`. The upstream documentation
change is on `docs/fix-archived-memory-tool-context`; the verification infrastructure
is maintained separately in this fork.

## What is tested

| Website release line | Published framework | Complete classes | Positive tests |
| --- | --- | ---: | ---: |
| 1.x | 1.1.2.2 | 6 | 7 |
| 2.0.x | 2.0.3.0 | 6 | 7 |
| 2.1.x (default) | 2.1.0.1 | 2 | 2 |

The archived classes cover read, missing-key read, write, cross-session Store
sharing, configuration metadata, state access, and state updates. The current
release runs the two affected context-engineering classes.

`ReactAgent`, `AgentToolNode`, `FunctionToolCallback`, `RunnableConfig`,
`OverAllState`, and `MemoryStore` are the published framework implementation.
Only the model responses are scripted. No provider API key or GPU is needed.
The scripted model requests real tools and verifies the real `ToolResponseMessage`;
it never supplies an expected business answer as its final assistant message.

## Reproduce

Requirements: a full JDK 21, Maven 3.9.1 or newer, Python 3.10 or newer, and access
to Maven Central. From the root of a checkout of `verify/memory-tool-context`, run:

```sh
python3 tools/memory-docs-verification/run_matrix.py --repo .
```

Maven may also be passed explicitly with `--maven /absolute/path/to/mvn`.
To run one release line, add `--version 1.x`, `--version 2.0.x`, or
`--version 2.1.x`.

The command compiles fresh classes for every run, executes the same assertions,
records Surefire XML and Maven logs, and checks the exact test set and failure
set. It performs three runs for each release:

1. `fixed`: the code is extracted verbatim from the repaired MDX blocks.
2. `legacy-key`: only `.get(AGENT_CONFIG_CONTEXT_KEY)` is changed to `.get("config")`.
3. `legacy-state-keys`: only the two state constant lookups are changed to their old strings.

The negative runs are expected to fail at runtime. A dependency resolution or
compilation failure never counts as a successful reproduction. Each expected
failure must identify the corresponding missing configuration/state object.
The test assertions do not change between modes. The extraction manifests record
the document and Java-source SHA256 values and exact replacement counts.

The launcher handles an HTTP proxy through a temporary private Maven settings
file when needed. It preserves TLS verification and removes the settings file
after Maven exits. It leaves the generated sources in the fixed 1.x state on exit.
Generated Java, Maven output, Python caches, and results are ignored by Git.

## Previous cloud verification

The same harness and documentation content previously produced these results
in the cloud development environment with JDK 21.0.13.1 and Maven 3.9.11,
compiling the Java examples with `--release 17`:

| Framework | Fixed | Old config key | Old state keys |
| --- | --- | --- | --- |
| 1.1.2.2 | 7 passed | 6 expected failures, 1 passed | 2 expected failures, 5 passed |
| 2.0.3.0 | 7 passed | 6 expected failures, 1 passed | 2 expected failures, 5 passed |
| 2.1.0.1 | 2 passed | 1 expected failure, 1 passed | 2 expected failures |

There are 9 runs / 48 test executions. The 16 positive tests pass, while reverting
the configuration key produces 13 expected failures and reverting the state keys
produces 6 expected failures. Historical result files are not committed here;
running the harness generates fresh evidence under `results/`.

The Store tests prove in-process cross-session sharing. They do not claim
durability across process restarts or an external model provider's tool-selection
quality. Other chapters and unrelated ModelHook examples are outside this repair.

## GitHub Actions

`.github/workflows/verify-memory-docs.yml` runs on pushes to
`verify/memory-tool-context`. Its three jobs use separate workspaces and read-only
repository permissions. Each job uploads its newly generated `summary.json`,
extraction manifests, Maven logs, and Surefire reports, including when a check fails.

Check the actual workflow run and uploaded artifacts for the result of a specific
commit. The previous cloud results above do not assert that an Actions run passed.
