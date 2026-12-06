"""Unified cross-platform parity verifier for Musnim (macOS, Windows, Linux).

Collects exact toolchain versions, runs the full pytest suite and all SVG
diagnostics (asserting 0 remaining <text> nodes and 0 unassigned ledger lines),
measures Layer B outlined text bounding boxes, and optionally renders and runs
QA across the four key validation scenes (M3.1, M3.2, Bach BWV 772, Chopin).

Usage:
    python scripts/verify_platform_parity.py
    python scripts/verify_platform_parity.py --check-existing-renders
    python scripts/verify_platform_parity.py --with-renders
"""
from __future__ import annotations

import argparse
import array
from datetime import datetime, timezone
import importlib
import json
import math
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")


def subprocess_utf8_env(base_env: dict[str, str] | None = None) -> dict[str, str]:
    """Return a subprocess environment forcing UTF-8 I/O on Windows pipes."""
    env = dict(os.environ if base_env is None else base_env)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return env

ROOT = Path(__file__).resolve().parents[1]
MUSNIM_SRC = ROOT / "extensions" / "musnim" / "src"
if str(MUSNIM_SRC) not in sys.path:
    sys.path.insert(0, str(MUSNIM_SRC))

from musnim import LilyPondRenderer, count_svg_text_nodes  # noqa: E402
from musnim.engraving import LilyPondError, _locate_lilypond  # noqa: E402
from musnim.video_qa import VideoQAError, assess_media, inspect_with_ffprobe  # noqa: E402

SVG_DIAGNOSTIC_SCRIPTS: tuple[str, ...] = (
    "scripts/verify_lilypond.py",
    "scripts/inspect_semantic_notes.py",
    "scripts/inspect_score_drawing.py",
    "scripts/inspect_polyphonic_score.py",
    "scripts/inspect_bwv772.py",
    "scripts/inspect_chopin_op28_20.py",
)

RENDER_CUTS: tuple[dict, ...] = (
    {
        "id": "M3.1",
        "label": "M3.1 · Naturmotiv progressive drawing",
        "scene_file": "projects/ZAR-001/scenes/score_drawing_demo.py",
        "scene_class": "AnimatedScoreDrawingDemo",
        "quality_flag": "-ql",
        "qa_script": "scripts/qa_score_drawing_video.py",
        "expected_mp4": "media/videos/score_drawing_demo/480p15/AnimatedScoreDrawingDemo.mp4",
        "expected_duration": 20.0,
        "tolerance": 1.5,
    },
    {
        "id": "M3.2",
        "label": "M3.2 · Polyphonic multi-system ledgers",
        "scene_file": "projects/ZAR-001/scenes/polyphonic_score_drawing_demo.py",
        "scene_class": "PolyphonicScoreDrawingDemo",
        "quality_flag": "-ql",
        "qa_script": "scripts/qa_polyphonic_score_video.py",
        "expected_mp4": "media/videos/polyphonic_score_drawing_demo/480p15/PolyphonicScoreDrawingDemo.mp4",
        "expected_duration": 22.0,
        "tolerance": 1.5,
    },
    {
        "id": "BACH_720P30",
        "label": "Bach BWV 772 · Live writing + Keyboard + Circle (720p30)",
        "scene_file": "projects/studies/bach_bwv772/scenes/bwv772_write_views_demo.py",
        "scene_class": "BachInvention1WriteViewsDemo",
        "quality_flag": "-qm",
        "qa_script": "scripts/qa_bwv772_write_views_video.py",
        "expected_mp4": "media/videos/bwv772_write_views_demo/720p30/BachInvention1WriteViewsDemo.mp4",
        "expected_duration": 20.0,
        "tolerance": 4.0,
    },
    {
        "id": "CHOPIN_720P30",
        "label": "Chopin Op. 28 No. 20 · Live writing + Keyboard + Tonnetz (720p30)",
        "scene_file": "projects/studies/chopin_op28_20/scenes/chopin_op28_20_write_pilot.py",
        "scene_class": "ChopinPrelude20WritePilotDemo",
        "quality_flag": "-qm",
        "qa_script": "scripts/qa_chopin_write_pilot_video.py",
        "expected_mp4": "media/videos/chopin_op28_20_write_pilot/720p30/ChopinPrelude20WritePilotDemo.mp4",
        "expected_duration": 27.5,
        "tolerance": 4.0,
        "rms_windows": {"ff": (4.5, 10.0), "p": (22.0, 3.8)},
    },
)


def _cmd_first_line(cmd: list[str]) -> str | None:
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=subprocess_utf8_env(),
            timeout=20,
            check=False,
        )
    except OSError:
        return None
    text = (proc.stdout or proc.stderr or "").strip()
    return text.splitlines()[0].strip() if text else None


def _module_version(module_name: str, attr: str = "__version__") -> str | None:
    try:
        mod = importlib.import_module(module_name)
    except ImportError:
        return None
    if module_name == "cairo":
        py_ver = getattr(mod, "version", None)
        c_ver = mod.cairo_version_string() if hasattr(mod, "cairo_version_string") else None
        return f"pycairo {py_ver} (cairo {c_ver})" if c_ver else str(py_ver)
    return str(getattr(mod, attr, "installed"))


def collect_environment() -> dict:
    lily_path: str | None = None
    lily_ver: str | None = None
    try:
        lily_path = _locate_lilypond(None)
        lily_ver = _cmd_first_line([lily_path, "--version"])
    except LilyPondError:
        lily_path = None

    ffmpeg_path = shutil.which("ffmpeg")
    ffprobe_path = shutil.which("ffprobe")
    return {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "os": platform.system(),
        "os_release": platform.release(),
        "os_version": platform.version(),
        "architecture": platform.machine(),
        "python": platform.python_version(),
        "python_executable": sys.executable,
        "packages": {
            "manim": _module_version("manim"),
            "musnim": _module_version("musnim"),
            "numpy": _module_version("numpy"),
            "av": _module_version("av"),
            "pycairo": _module_version("cairo"),
        },
        "binaries": {
            "lilypond": {"path": lily_path, "version": lily_ver},
            "ffmpeg": {
                "path": ffmpeg_path,
                "version": _cmd_first_line([ffmpeg_path, "-version"]) if ffmpeg_path else None,
            },
            "ffprobe": {
                "path": ffprobe_path,
                "version": _cmd_first_line([ffprobe_path, "-version"]) if ffprobe_path else None,
            },
        },
    }


def _run_step(cmd: list[str], *, cwd: Path = ROOT, timeout: int = 300) -> dict:
    proc = subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=subprocess_utf8_env(),
        timeout=timeout,
        check=False,
    )
    return {
        "command": cmd,
        "returncode": proc.returncode,
        "ok": proc.returncode == 0,
        "stdout_tail": "\n".join(proc.stdout.strip().splitlines()[-12:]),
        "stderr_tail": "\n".join(proc.stderr.strip().splitlines()[-12:]),
    }


def measure_segment_rms(mp4: Path, start_s: float, duration_s: float) -> float:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg no disponible para medir RMS")
    raw = subprocess.check_output(
        [
            ffmpeg, "-v", "error",
            "-ss", f"{start_s:.3f}", "-t", f"{duration_s:.3f}",
            "-i", str(mp4),
            "-ac", "1", "-ar", "44100", "-f", "s16le", "-",
        ]
    )
    samples = array.array("h")
    samples.frombytes(raw)
    if not samples:
        raise RuntimeError(f"Sin muestras PCM en [{start_s}, {start_s + duration_s}]")
    return round(math.sqrt(sum(s * s for s in samples) / len(samples)), 2)


def collect_svg_parity_metrics() -> dict:
    """Measure deterministic SVG metrics and Layer B outlined text bounding boxes."""
    from musnim.score_drawing_mobject import DrawingScore
    from musnim.score_layers import select_score_layers

    renderer = LilyPondRenderer()
    targets = {
        "polyphonic_m3_2": (
            ROOT / "projects" / "ZAR-001" / "score" / "polyphonic_ledgers.ly",
            ROOT / "projects" / "ZAR-001" / "_build" / "lilypond",
        ),
        "bach_bwv772": (
            ROOT / "projects" / "studies" / "bach_bwv772" / "score" / "bwv772_mm1_4.ly",
            ROOT / "projects" / "studies" / "bach_bwv772" / "_build" / "lilypond",
        ),
        "chopin_op28_20": (
            ROOT / "projects" / "studies" / "chopin_op28_20" / "score" / "chopin_op28_20_mm1_5.ly",
            ROOT / "projects" / "studies" / "chopin_op28_20" / "_build" / "lilypond",
        ),
    }

    metrics: dict[str, dict] = {}
    for name, (ly_path, out_dir) in targets.items():
        art = renderer.render_score(ly_path, out_dir)
        text_nodes = count_svg_text_nodes(art.svg)
        score = DrawingScore(art.svg)
        score.scale_to_fit_width(11.6)
        assoc, _ = score.ledger_association()
        entry: dict = {
            "svg": art.svg.name,
            "remaining_text_nodes": text_nodes,
            "note_count": len(score.note_refs),
            "systems": list(score.systems()),
            "assigned_ledgers": sum(len(v) for v in assoc.ledgers_by_note.values()),
            "unassigned_ledgers": len(assoc.unassigned_segments),
        }
        if name == "chopin_op28_20":
            outlined_bboxes: dict[str, list[dict]] = {}
            for role in ("tempo", "text-script", "bar-number", "dynamic"):
                items = []
                for ref in select_score_layers(score.score_layers, role):
                    mob = score._try_resolve_graphic(ref)
                    if mob is None:
                        continue
                    items.append(
                        {
                            "svg_id": ref.svg_id,
                            "text": ref.text or ref.subtype,
                            "width": round(float(mob.width), 4),
                            "height": round(float(mob.height), 4),
                            "cx": round(float(mob.get_center()[0]), 4),
                            "cy": round(float(mob.get_center()[1]), 4),
                        }
                    )
                outlined_bboxes[role] = items
            entry["outlined_text_bboxes"] = outlined_bboxes
        metrics[name] = entry
    return metrics


def format_markdown_report(report: dict) -> str:
    env = report["environment"]
    pkgs = env["packages"]
    bins = env["binaries"]
    lines = [
        f"# Musnim Platform Parity Report — {env['os']} ({env['architecture']})",
        "",
        f"- **Timestamp (UTC):** `{env['timestamp_utc']}`",
        f"- **OS:** `{env['os']} {env['os_release']}` (`{env['architecture']}`)",
        f"- **Python:** `{env['python']}` (`{env['python_executable']}`)",
        f"- **Packages:** Manim `{pkgs['manim']}`, Musnim `{pkgs['musnim']}`, NumPy `{pkgs['numpy']}`, PyAV `{pkgs['av']}`, PyCairo `{pkgs['pycairo']}`",
        f"- **LilyPond:** `{bins['lilypond']['version']}` (`{bins['lilypond']['path']}`)",
        f"- **FFmpeg:** `{bins['ffmpeg']['version']}`",
        "",
        "## 1. Unit Tests (`pytest`)",
        f"- **Status:** {'PASS' if report['pytest']['ok'] else 'FAIL'}",
        f"- **Summary:** `{report['pytest']['stdout_tail'].splitlines()[-1] if report['pytest']['stdout_tail'] else ''}`",
        "",
        "## 2. SVG Diagnostics & Layer Metrics",
        "| Score | Remaining `<text>` | Notes | Systems | Ledgers (assigned / unassigned) |",
        "|---|---:|---:|---|---:|",
    ]
    for name, m in report.get("svg_metrics", {}).items():
        lines.append(
            f"| `{name}` | {m['remaining_text_nodes']} | {m['note_count']} | {m['systems']} | {m['assigned_ledgers']} / {m['unassigned_ledgers']} |"
        )

    chopin_bboxes = report.get("svg_metrics", {}).get("chopin_op28_20", {}).get("outlined_text_bboxes")
    if chopin_bboxes:
        lines.extend([
            "",
            "### Chopin Layer B Outlined Text Bounding Boxes (`scale_to_fit_width(11.6)`)",
            "| Role | Text / Subtype | Width | Height | Center (x, y) |",
            "|---|---|---:|---:|---:|",
        ])
        for role, items in chopin_bboxes.items():
            for it in items:
                lines.append(
                    f"| `{role}` | `{it['text']}` | {it['width']:.4f} | {it['height']:.4f} | ({it['cx']:.4f}, {it['cy']:.4f}) |"
                )

    if report.get("renders"):
        lines.extend([
            "",
            "## 3. Rendered Video QA",
            "| Cut | Status | Duration (s) | Resolution @ FPS | Codecs | Dynamic RMS (`ff`/`p`) |",
            "|---|---|---:|---|---|---|",
        ])
        for cut in report["renders"]:
            qa = cut.get("media") or {}
            rms = cut.get("rms")
            rms_str = (
                f"{rms['ff']:.1f} / {rms['p']:.1f} (**{rms['ratio']:.2f}x**)"
                if rms
                else "—"
            )
            res_str = (
                f"{qa['width']}x{qa['height']} @ {qa['fps']}fps"
                if qa
                else "—"
            )
            codec_str = (
                f"{qa.get('video_codec', '?')} / {qa.get('audio_codec', '?')}"
                if qa
                else "—"
            )
            lines.append(
                f"| `{cut['id']}` | {'PASS' if cut['ok'] else 'FAIL'} | {qa.get('duration_seconds', '—')} | {res_str} | {codec_str} | {rms_str} |"
            )

    lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Unified Musnim cross-platform parity verification (macOS, Windows, Linux)."
    )
    parser.add_argument(
        "--with-renders",
        action="store_true",
        help="Render and QA M3.1, M3.2, Bach 720p30, and Chopin 720p30.",
    )
    parser.add_argument(
        "--check-existing-renders",
        action="store_true",
        help="Run QA and RMS parity checks on already-rendered MP4s without re-rendering.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "media" / "parity",
        help="Directory where JSON and Markdown parity reports are written.",
    )
    args = parser.parse_args()

    print("== Musnim: Verificador unificado de paridad multiplataforma ==")
    env = collect_environment()
    print(f"SO: {env['os']} {env['os_release']} ({env['architecture']}) | Python {env['python']}")
    print(
        f"Manim={env['packages']['manim']} | PyCairo={env['packages']['pycairo']} | "
        f"PyAV={env['packages']['av']}"
    )
    print(f"LilyPond: {env['binaries']['lilypond']['version']} ({env['binaries']['lilypond']['path']})")
    print(f"FFmpeg:   {env['binaries']['ffmpeg']['version']}")

    failed = False

    # 1. Full pytest suite
    print("\n[1/4] Ejecutando suite pytest...")
    pytest_res = _run_step(
        [
            sys.executable, "-m", "pytest",
            "-c", str(ROOT / "extensions" / "musnim" / "pyproject.toml"),
            str(ROOT / "extensions" / "musnim" / "tests"),
            "-q",
        ]
    )
    print(pytest_res["stdout_tail"].splitlines()[-1] if pytest_res["stdout_tail"] else "(sin salida)")
    if not pytest_res["ok"]:
        failed = True
        print(pytest_res["stderr_tail"])

    # 2. SVG diagnostic scripts
    print("\n[2/4] Ejecutando diagnósticos SVG (6 scripts)...")
    diag_results: dict[str, dict] = {}
    for rel_script in SVG_DIAGNOSTIC_SCRIPTS:
        res = _run_step([sys.executable, str(ROOT / rel_script)])
        diag_results[rel_script] = res
        status = "OK" if res["ok"] else "FAIL"
        last_line = res["stdout_tail"].splitlines()[-1] if res["stdout_tail"] else res["stderr_tail"]
        print(f"  [{status}] {rel_script} -> {last_line}")
        if not res["ok"]:
            failed = True

    # 3. Direct SVG metrics & Layer B bounding boxes
    print("\n[3/4] Midiendo métricas SVG y bounding boxes de texto vectorizado...")
    svg_metrics = collect_svg_parity_metrics()
    for name, m in svg_metrics.items():
        print(
            f"  {name}: text={m['remaining_text_nodes']}, notes={m['note_count']}, "
            f"ledgers={m['assigned_ledgers']} (unassigned={m['unassigned_ledgers']})"
        )
        if m["remaining_text_nodes"] != 0 or m["unassigned_ledgers"] != 0:
            failed = True

    # 4. Optional renders / existing render QA
    render_reports: list[dict] = []
    if args.with_renders or args.check_existing_renders:
        mode_lbl = "render + QA" if args.with_renders else "QA sobre renders existentes"
        print(f"\n[4/4] Validación audiovisual ({mode_lbl})...")
        for cut in RENDER_CUTS:
            entry: dict = {"id": cut["id"], "label": cut["label"], "ok": True}
            if args.with_renders:
                r_res = _run_step(
                    [
                        sys.executable, "-m", "manim",
                        cut["quality_flag"],
                        str(ROOT / cut["scene_file"]),
                        cut["scene_class"],
                    ],
                    timeout=360,
                )
                entry["render_ok"] = r_res["ok"]
                if not r_res["ok"]:
                    entry["ok"] = False
                    entry["error"] = r_res["stderr_tail"]
                    failed = True
                    render_reports.append(entry)
                    print(f"  [FAIL] {cut['id']}: fallo al renderizar")
                    continue

            mp4_path = ROOT / cut["expected_mp4"]
            if not mp4_path.is_file():
                entry["ok"] = False
                entry["error"] = f"MP4 no encontrado: {mp4_path}"
                failed = True
                render_reports.append(entry)
                print(f"  [FAIL] {cut['id']}: falta {cut['expected_mp4']}")
                continue

            qa_res = _run_step([sys.executable, str(ROOT / cut["qa_script"])])
            entry["qa_script_ok"] = qa_res["ok"]
            if not qa_res["ok"]:
                entry["ok"] = False
                entry["error"] = qa_res["stderr_tail"] or qa_res["stdout_tail"]
                failed = True

            try:
                media = assess_media(
                    inspect_with_ffprobe(mp4_path),
                    expected_duration=cut["expected_duration"],
                    tolerance=cut["tolerance"],
                )
                entry["media"] = media
            except VideoQAError as exc:
                entry["ok"] = False
                entry["error"] = str(exc)
                failed = True

            if "rms_windows" in cut and entry["ok"]:
                ff_start, ff_dur = cut["rms_windows"]["ff"]
                p_start, p_dur = cut["rms_windows"]["p"]
                rms_ff = measure_segment_rms(mp4_path, ff_start, ff_dur)
                rms_p = measure_segment_rms(mp4_path, p_start, p_dur)
                ratio = round(rms_ff / rms_p, 2) if rms_p > 0 else 0.0
                entry["rms"] = {"ff": rms_ff, "p": rms_p, "ratio": ratio}

            status = "OK" if entry["ok"] else "FAIL"
            media_txt = (
                f"{entry['media']['duration_seconds']}s {entry['media']['width']}x{entry['media']['height']}@{entry['media']['fps']}fps"
                if "media" in entry
                else entry.get("error", "")
            )
            rms_txt = f" | RMS ff/p={entry['rms']['ratio']}x" if "rms" in entry else ""
            print(f"  [{status}] {cut['id']}: {media_txt}{rms_txt}")
            render_reports.append(entry)
    else:
        print("\n[4/4] Renders omitidos (usa --with-renders o --check-existing-renders).")

    report = {
        "ok": not failed,
        "environment": env,
        "pytest": pytest_res,
        "diagnostics": diag_results,
        "svg_metrics": svg_metrics,
        "renders": render_reports,
    }

    args.output_dir.mkdir(parents=True, exist_ok=True)
    slug = f"{env['os'].lower()}_{env['architecture'].lower()}"
    json_path = args.output_dir / f"{slug}_parity_report.json"
    md_path = args.output_dir / f"{slug}_parity_report.md"
    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    md_path.write_text(format_markdown_report(report), encoding="utf-8")

    print(f"\nReporte JSON:     {json_path}")
    print(f"Reporte Markdown: {md_path}")
    if failed:
        raise SystemExit("PARITY CHECK FAILED: revisa el reporte generado.")
    print("OK: verificación de paridad multiplataforma aprobada.")


if __name__ == "__main__":
    main()
