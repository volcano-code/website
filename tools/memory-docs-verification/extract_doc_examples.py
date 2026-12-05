#!/usr/bin/env python3
"""Extract the actual MDX examples; never repair Java source while extracting."""

import argparse
import hashlib
import json
import re
from pathlib import Path


EXAMPLES = {
    "advanced/memory.md": (
        "ReadMemoryExample", "WriteMemoryExample", "CrossSessionMemoryExample"
    ),
    "tutorials/memory.md": ("UserInfoTool",),
    "advanced/context-engineering.md": ("StatefulTool", "StateModifyingTool"),
}
FRAMEWORK_VERSIONS = {"1.x": "1.1.2.2", "2.0.x": "2.0.3.0", "2.1.x": "2.1.0.1"}
BLOCK = re.compile(r"<Code\b[^>]*>\s*\{\s*`(?P<source>.*?)`\s*\}\s*</Code>", re.S)


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def extract(repo: Path, version: str, output: Path, legacy: bool = False,
            legacy_state: bool = False) -> dict:
    current = version == "2.1.x"
    root = ((repo / "docs") if current else repo / "versioned_docs" / f"version-{version}") / "frameworks/agent-framework"
    examples = {"advanced/context-engineering.md": EXAMPLES["advanced/context-engineering.md"]} if current else EXAMPLES
    output.mkdir(parents=True, exist_ok=True)
    allowed = {name for names in EXAMPLES.values() for name in names}
    expected = {name for names in examples.values() for name in names}
    # The output directory is dedicated to these generated Java files.
    unexpected = {path.stem for path in output.glob("*.java")} - allowed
    if unexpected:
        raise ValueError(f"Refusing to mix generated sources with unknown classes: {unexpected}")
    for path in output.glob("*.java"):
        if path.stem not in expected:
            path.unlink()
    mode = "legacy-key" if legacy else "legacy-state-keys" if legacy_state else "fixed"
    manifest = {"docs_version": version, "framework_version": FRAMEWORK_VERSIONS[version],
                "mode": mode, "examples": []}
    total_replacements = 0
    total_state_replacements = 0
    for relative_path, names in examples.items():
        path = root / relative_path
        document = path.read_text(encoding="utf-8")
        blocks = list(BLOCK.finditer(document))
        for name in names:
            matches = [block for block in blocks
                       if re.search(rf"^public class {name}\b", block["source"], re.M)]
            if len(matches) != 1:
                raise ValueError(f"Expected exactly one complete {name} class in {path}, found {len(matches)}")
            block = matches[0]
            source = block["source"]
            if "${" in source or "`" in source:
                raise ValueError(f"Unsupported MDX interpolation in {name}")
            # These examples deliberately need no JS template escape processing.
            if "\\" in source:
                raise ValueError(f"Template escapes require explicit review in {name}")
            rendered = source
            replacements = rendered.count(".get(AGENT_CONFIG_CONTEXT_KEY)") if legacy else 0
            if legacy:
                rendered = rendered.replace(".get(AGENT_CONFIG_CONTEXT_KEY)", '.get("config")')
                total_replacements += replacements
            state_replacements = 0
            if legacy_state:
                for constant, old_key in (("AGENT_STATE_CONTEXT_KEY", "state"),
                                          ("AGENT_STATE_FOR_UPDATE_CONTEXT_KEY", "extraState")):
                    match = f".get({constant})"
                    state_replacements += rendered.count(match)
                    rendered = rendered.replace(match, f'.get("{old_key}")')
                total_state_replacements += state_replacements
            (output / f"{name}.java").write_text(rendered + "\n", encoding="utf-8")
            manifest["examples"].append({
                "class": name,
                "path": str(path.relative_to(repo)),
                "start_line": document[:block.start("source")].count("\n") + 1,
                "document_sha256": digest(document),
                "source_sha256": digest(source + "\n"),
                "generated_sha256": digest(rendered + "\n"),
                "legacy_key_replacements": replacements,
                "legacy_state_key_replacements": state_replacements,
            })
    expected_config_replacements = 1 if current else 6
    if legacy and total_replacements != expected_config_replacements:
        raise ValueError(f"Expected exactly {expected_config_replacements} config-key replacements, got {total_replacements}")
    if legacy_state and total_state_replacements != 2:
        raise ValueError(f"Expected exactly 2 state-key replacements, got {total_state_replacements}")
    manifest["legacy_key_replacements"] = total_replacements
    manifest["legacy_state_key_replacements"] = total_state_replacements
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--version", choices=FRAMEWORK_VERSIONS, required=True)
    parser.add_argument("--output", type=Path, default=Path(__file__).parent / "src/main/java")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--legacy-key", action="store_true")
    modes.add_argument("--legacy-state-keys", action="store_true")
    parser.add_argument("--manifest", type=Path)
    args = parser.parse_args()
    manifest = extract(args.repo.resolve(), args.version, args.output.resolve(),
                       args.legacy_key, args.legacy_state_keys)
    if args.manifest:
        args.manifest.parent.mkdir(parents=True, exist_ok=True)
        args.manifest.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"version": args.version, "mode": manifest["mode"],
                      "classes": len(manifest["examples"]),
                      "legacy_key_replacements": manifest["legacy_key_replacements"]}))


if __name__ == "__main__":
    main()
