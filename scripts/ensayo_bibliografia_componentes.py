#!/usr/bin/env python3
"""Run isolated refextract and AnyStyle probes and sample process-tree PSS/CPU."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GOLD_PATH = ROOT / "docs/02_arquitectura_y_sistema/datos_gold_bibliografia_etapas_2026-11-12.json"
SAMPLE_INTERVAL = 0.1


def file_sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def process_tree_snapshot(roots: list[int]) -> dict:
    processes: dict[int, tuple[int, int, int]] = {}
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            raw = (entry / "stat").read_text()
            fields = raw[raw.rfind(")") + 2:].split()
            ppid = int(fields[1])
            ticks = int(fields[11]) + int(fields[12])
            rss_pages = int((entry / "statm").read_text().split()[1])
            processes[int(entry.name)] = (ppid, ticks, rss_pages)
        except (OSError, ValueError, IndexError):
            continue
    selected = {pid for pid in roots if pid in processes}
    changed = True
    while changed:
        changed = False
        for pid, (ppid, _ticks, _rss) in processes.items():
            if pid not in selected and ppid in selected:
                selected.add(pid)
                changed = True
    pss = 0
    rss = 0
    ticks = 0
    incomplete = []
    page_kib = os.sysconf("SC_PAGE_SIZE") // 1024
    for pid in selected:
        _ppid, process_ticks, rss_pages = processes[pid]
        ticks += process_ticks
        rss += rss_pages * page_kib
        try:
            rollup = (Path("/proc") / str(pid) / "smaps_rollup").read_text()
            match = re.search(r"^Pss:\s+(\d+)\s+kB", rollup, re.MULTILINE)
            if match:
                pss += int(match.group(1))
            else:
                incomplete.append(pid)
        except FileNotFoundError:
            # Ignore processes that exited between /proc enumeration and smaps read.
            continue
        except (PermissionError, OSError):
            incomplete.append(pid)
    return {"pss_kib": pss if not incomplete else None, "pss_complete": not incomplete,
            "pss_incomplete_pids": incomplete, "rss_kib": rss, "cpu_ticks": ticks, "pids": sorted(selected)}


def docker_state(cli: str, name: str) -> tuple[bool | None, int | None]:
    try:
        result = subprocess.run([cli, "inspect", name, "--format", "{{.State.Running}} {{.State.Pid}}"],
                                capture_output=True, text=True, timeout=2)
        if result.returncode == 0:
            running, raw_pid = result.stdout.strip().split(maxsplit=1)
            value = int(raw_pid)
            return running.casefold() == "true", value or None
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return None, None


def run_sampled(command: list[str], *, container_name: str | None = None,
                docker_cli: str = "docker", timeout: int = 300) -> dict:
    with tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr:
        started = time.perf_counter()
        process = subprocess.Popen(command, stdout=stdout, stderr=stderr, env={**os.environ, "PYTHONUNBUFFERED": "1"})
        root = process.pid
        peak_pss = 0
        peak_rss = 0
        peak_cpu_ticks = 0
        pss_complete = True
        incomplete_samples = 0
        sample_count = 0
        container_seen = False
        container_finished = False
        container_root = None
        last_container_poll = 0.0
        last_snapshot = {"cpu_ticks": 0}
        while process.poll() is None:
            roots = [root]
            if container_name:
                if time.perf_counter() - last_container_poll >= 0.25:
                    running, container_root = docker_state(docker_cli, container_name)
                    if container_seen and running is False and container_root is None:
                        container_finished = True
                    last_container_poll = time.perf_counter()
                if container_root:
                    container_seen = True
                    roots.append(container_root)
            snapshot = process_tree_snapshot(roots)
            target_visible = not container_name or container_root is not None
            sample_pss_complete = snapshot["pss_complete"] and target_visible
            if container_name and container_root is None and (not container_seen or container_finished):
                # Ignore Docker daemon startup and the short post-exit tail.
                pass
            elif sample_pss_complete:
                peak_pss = max(peak_pss, snapshot["pss_kib"] or 0)
            else:
                pss_complete = False
                incomplete_samples += 1
            peak_rss = max(peak_rss, snapshot["rss_kib"])
            peak_cpu_ticks = max(peak_cpu_ticks, snapshot["cpu_ticks"])
            last_snapshot = snapshot
            sample_count += 1
            if time.perf_counter() - started > timeout:
                process.kill()
                process.wait()
                raise TimeoutError(f"Timed out: {command[0]}")
            time.sleep(SAMPLE_INTERVAL)
        return_code = process.wait()
        elapsed = time.perf_counter() - started
        stdout.seek(0)
        stderr.seek(0)
        if container_name and not container_seen:
            pss_complete = False
            incomplete_samples += 1
        return {"command": command, "exit_code": return_code, "elapsed_seconds": elapsed,
                "peak_process_tree_pss_kib": peak_pss if pss_complete else None,
                "pss_complete": pss_complete, "pss_incomplete_sample_count": incomplete_samples,
                "peak_process_tree_rss_kib": peak_rss,
                "cpu_process_tree_seconds_approx": peak_cpu_ticks / os.sysconf("SC_CLK_TCK"),
                "sample_interval_seconds": SAMPLE_INTERVAL, "sample_count": sample_count,
                "stdout": stdout.read().decode("utf-8", "replace"),
                "stderr_tail": stderr.read().decode("utf-8", "replace")[-4000:]}


def get_pdf_text(path: Path, first: int | None = None, last: int | None = None) -> str:
    command = ["pdftotext", "-layout"]
    if first is not None:
        command.extend(["-f", str(first), "-l", str(last)])
    command.extend([str(path), "-"])
    result = subprocess.run(command, capture_output=True, text=True, check=True, timeout=180)
    return result.stdout


def parse_output(sample: dict, *, label: str) -> dict:
    if sample["exit_code"] != 0:
        return {"status": "FAILED", "measurement": {key: sample[key] for key in (
            "exit_code", "elapsed_seconds", "peak_process_tree_pss_kib", "pss_complete",
            "peak_process_tree_rss_kib", "cpu_process_tree_seconds_approx", "stderr_tail")}}
    try:
        payload = json.loads(sample["stdout"])
    except json.JSONDecodeError as exc:
        return {"status": "INVALID_JSON", "error": str(exc), "measurement": sample}
    return {"status": "MEASURED", "measurement": {key: sample[key] for key in (
        "exit_code", "elapsed_seconds", "peak_process_tree_pss_kib", "pss_complete",
        "pss_incomplete_sample_count", "peak_process_tree_rss_kib", "cpu_process_tree_seconds_approx",
        "sample_interval_seconds", "sample_count")}, "result": payload}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--refextract-python", type=Path, required=True)
    parser.add_argument("--anystyle-image", required=True)
    parser.add_argument("--docker", default="docker")
    parser.add_argument("--output", type=Path, default=ROOT / "docs/02_arquitectura_y_sistema/datos_brutos_componentes_bibliografia_2026-11-12.json")
    args = parser.parse_args()
    if subprocess.run([args.docker, "image", "inspect", args.anystyle_image], capture_output=True).returncode != 0:
        raise SystemExit(f"AnyStyle image not present locally: {args.anystyle_image}; build it first")
    gold = json.loads(GOLD_PATH.read_text(encoding="utf-8"))
    image_info = subprocess.run([args.docker, "image", "inspect", args.anystyle_image],
                                capture_output=True, text=True, check=True, timeout=30)
    image_record = json.loads(image_info.stdout)[0]
    documents = {}
    with tempfile.TemporaryDirectory(prefix="tesismcp-bibliography-components-") as temp_name:
        temp_root = Path(temp_name)
        for document in gold["documents"]:
            path = ROOT / document["path"]
            first, last = document["section_pages"]["first"], document["section_pages"]["last"]
            full_text = get_pdf_text(path)
            section_text = get_pdf_text(path, first, last)
            full_path = temp_root / f"{document['id']}.full.txt"
            section_path = temp_root / f"{document['id']}.section.txt"
            full_path.write_text(full_text, encoding="utf-8")
            section_path.write_text(section_text, encoding="utf-8")
            record = {"input": {"path": document["path"], "sha256": file_sha(path),
                                "full_text_characters": len(full_text), "section_text_characters": len(section_text),
                                "gold_physical_section_pages": [first, last],
                                "source_text": "pdftotext -layout; no network/API calls"}, "refextract": {}, "anystyle": {}}
            ref_command = [str(args.refextract_python), str(ROOT / "scripts/bibliografia_refextract_probe.py"),
                           str(full_path), str(section_path)]
            measured = run_sampled(ref_command)
            record["refextract"] = parse_output(measured, label="refextract")
            for mode, input_path in (("full_document", full_path), ("gold_section_pages", section_path)):
                container_name = f"tesismcp-anystyle-{os.getpid()}-{document['id']}-{mode}".replace("_", "-")[:63]
                mount_root = temp_root.resolve()
                in_container = f"/probe/data/{input_path.name}"
                script_path = (ROOT / "scripts/bibliografia_anystyle_probe.rb").resolve()
                command = [args.docker, "run", "--name", container_name, "--network", "none",
                           "--memory", "1g", "--cpus", "2", "--volume", f"{mount_root}:/probe/data:ro",
                           "--volume", f"{script_path}:/probe/bibliografia_anystyle_probe.rb:ro",
                           args.anystyle_image, "ruby", "/probe/bibliografia_anystyle_probe.rb", "find", in_container]
                try:
                    measured = run_sampled(command, container_name=container_name, docker_cli=args.docker)
                finally:
                    subprocess.run([args.docker, "rm", "-f", container_name], capture_output=True, timeout=30)
                record["anystyle"][mode] = parse_output(measured, label=f"anystyle:{mode}")
            documents[document["id"]] = record
    output = {"schema_version": 1, "created_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
              "isolation": {"refextract_environment": str(args.refextract_python.parent),
                            "anystyle_image": args.anystyle_image, "anystyle_network": "none",
                            "anystyle_image_id": image_record.get("Id"),
                            "anystyle_image_repo_digests": image_record.get("RepoDigests", []),
                            "anystyle_image_created": image_record.get("Created"),
                            "anystyle_image_size_bytes": image_record.get("Size"),
                            "docker_memory_limit": "1g", "docker_cpu_limit": 2,
                            "process_tree_sample_interval_seconds": SAMPLE_INTERVAL,
                            "pss_and_rss_are_separate": True,
                            "peak_pss_is_null_if_any_sample_incomplete": True,
                            "pss_unavailable_note": "Container Ruby PSS is null because direct read of /proc/<host-PID>/smaps_rollup returned Permission denied in a separate isolated PID probe; measured process-tree RSS remains a separate statm value and is not used as PSS.",
                            "pdfs_sent_to_external_services": False}, "documents": documents}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "documents": len(documents),
                      "statuses": {key: {"refextract": row["refextract"]["status"],
                                         "anystyle": {mode: value["status"] for mode, value in row["anystyle"].items()}}
                                   for key, row in documents.items()}}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
