#!/usr/bin/env python3
"""Exercise the real catalogue exporter against a temporary public-source copy."""

from pathlib import Path
import tempfile
import shutil
import subprocess
import json
import argparse

parser = argparse.ArgumentParser(
    description="Verify full website export identity across agenda reordering and duplicate IDs."
)
parser.add_argument(
    "website", type=Path, help="Conference website checkout with installed Node dependencies"
)
website = parser.parse_args().website.resolve()
exporter = Path(__file__).resolve().with_name("export-website.mjs")
with tempfile.TemporaryDirectory(prefix="agenteng-export-stability-") as directory:
    root = Path(directory)
    shutil.copytree(website / "src", root / "src")
    shutil.copytree(website / "public", root / "public")
    shutil.copy2(website / "package.json", root / "package.json")
    (root / "node_modules").symlink_to(website / "node_modules", target_is_directory=True)
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(
        [
            "git",
            "-C",
            str(root),
            "-c",
            "user.name=Export test",
            "-c",
            "user.email=test@example.invalid",
            "commit",
            "--allow-empty",
            "-qm",
            "Export test fixture",
        ],
        check=True,
    )

    def export(name, ok=True):
        result = subprocess.run(
            ["node", str(exporter), str(root), str(root / name)], capture_output=True, text=True
        )
        assert (result.returncode == 0) == ok, result.stderr
        return json.loads((root / name).read_text()) if ok else result

    baseline = export("before.json")
    p = root / "src/data/agenda.ts"
    original = p.read_text()
    start = original.index("export const agenda: AgendaSlot[] = [")
    end = original.index("\n];", start)
    block = original[start:end]
    lines = block.splitlines()
    slots = [line for line in lines if line.strip().startswith("{ id:")]
    p.write_text(original[:start] + lines[0] + "\n" + "\n".join(reversed(slots)) + original[end:])
    reordered = export("after.json")
    assert {s["id"]: s for s in baseline["sessions"]} == {s["id"]: s for s in reordered["sessions"]}
    assert {s["id"]: s for s in baseline["sources"]} == {s["id"]: s for s in reordered["sources"]}
    p.write_text(original.replace('agenteng-london-2026-1"', 'agenteng-london-2026-0"', 1))
    rejected = export("bad.json", False)
    assert "unique, stable public id" in rejected.stderr
    assert not (root / "bad.json").exists()
    # London 2027 curated override drift guards (scripts/curated/london-2027.json).
    p.write_text(original)
    l27 = root / "src/data/london-2027.ts"
    l27_original = l27.read_text()
    curated = json.loads((exporter.parent / "curated" / "london-2027.json").read_text())
    stale = curated["expect_site"]["venue_name"]
    curated_name = curated["venue_details"]["name"]
    ok = export("l27-base.json")
    london27 = next(e for e in ok["events"] if e["id"] == "agenteng-london-2027")
    assert curated["venue"] == london27["venue"] and "Everyman" not in json.dumps(london27)
    assert "Everyman" not in json.dumps([f for f in ok["faqs"] if f["event_id"] == london27["id"]])

    def mutate(old_text, new_text):
        assert old_text in l27_original, old_text
        l27.write_text(l27_original.replace(old_text, new_text, 1))

    # The site publishes the curated venue now; the historical Everyman value is still accepted.
    caught_up = subprocess.run(
        ["node", str(exporter), str(root), str(root / "l27-venue.json")],
        capture_output=True,
        text=True,
    )
    assert caught_up.returncode == 0
    if f'name: "{curated_name}"' in l27_original:
        assert "venue override is redundant" in caught_up.stdout
        mutate(f'name: "{curated_name}"', f'name: "{stale}"')
        historical = subprocess.run(
            ["node", str(exporter), str(root), str(root / "l27-old-venue.json")],
            capture_output=True,
            text=True,
        )
        assert historical.returncode == 0 and "overrides the site venue" in historical.stdout
    mutate(f'name: "{curated_name}"', 'name: "Somewhere Else"')
    assert "London 2027 venue drift" in export("l27-bad-venue.json", False).stderr
    mutate('date: "2027-02-24"', 'date: "2027-03-17"')
    assert "London 2027 date drift" in export("l27-bad-date.json", False).stderr
    l27.write_text(l27_original)  # undo the date drift before the speaker check
    l27 = root / "src/data/london-2027-speakers.ts"
    l27_original = l27.read_text()
    mutate(
        "export const london2027ConfirmedSpeakers: London2027Speaker[] = [",
        "export const london2027ConfirmedSpeakers: London2027Speaker[] = ["
        ' { slug: "x", name: "Someone New", role: "Engineer", company: "Acme" },',
    )
    assert "London 2027 speaker drift" in export("l27-bad-speaker.json", False).stderr
    l27.write_text(l27_original)
    print(
        "Full exporter stability check passed: running-order reversal retains session/source IDs; duplicate IDs fail before writing; the London 2027 curated override fails on venue, date and speaker drift and accepts the curated and historical venues."
    )
