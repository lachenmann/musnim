"""Unit and Manim integration tests for tempo_map.py, audio timbres, and camera.py."""
from __future__ import annotations

import ast
from fractions import Fraction
import os
from pathlib import Path
import shutil
import wave

import numpy as np
import pytest

from musnim.engraving import LilyPondError
from musnim.note_event_audio import (
    AVAILABLE_TIMBRES,
    make_note_schedule,
    synthesize_scheduled_notes,
)
from musnim.semantic_notes import DynamicEvent, NoteEvent
from musnim.tempo_map import TempoMap
from musnim.timeline import ScoreTimeline, simulate_frame_locked_clock

REPO_ROOT = Path(__file__).resolve().parents[3]
TEMPO_MAP_FILE = (
    REPO_ROOT / "extensions" / "musnim" / "src" / "musnim" / "tempo_map.py"
)
CHOPIN_LY = (
    REPO_ROOT / "projects" / "studies" / "chopin_op28_20" / "score" / "chopin_op28_20_mm1_5.ly"
)


def _read_wav_float(path: Path) -> tuple[int, np.ndarray]:
    with wave.open(str(path), "rb") as wf:
        sr = wf.getframerate()
        raw = wf.readframes(wf.getnframes())
    data = np.frombuffer(raw, dtype="<i2").astype(np.float64) / 32767.0
    return sr, data


# ---------------------------------------------------------------------------
# Pure-Python TempoMap & ScoreTimeline tests (headless CI)
# ---------------------------------------------------------------------------


def test_tempo_map_has_no_manim_import():
    tree = ast.parse(TEMPO_MAP_FILE.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert not alias.name.startswith("manim")
        elif isinstance(node, ast.ImportFrom):
            assert not (node.module or "").startswith("manim")


def test_tempo_map_constant_ramps_fermata_caesura_and_reversibility():
    # 1. Constant tempo
    const = TempoMap.constant(120.0)
    assert const.beat_to_seconds(4) == pytest.approx(2.0, abs=1e-12)
    assert const.seconds_to_beat(2.0) == pytest.approx(4.0, abs=1e-12)

    # 2. Expressive curve: ritardando + fermata + caesura + accelerando
    curve = (
        TempoMap.constant(60.0)
        .with_ramp(4.0, 8.0, target_bpm=36.0)
        .with_fermata(7.0, extra_seconds=0.50)
        .with_caesura(8.0, pause_seconds=0.35)
        .with_tempo_change(8.0, bpm=48.0)
        .with_ramp(8.0, 12.0, target_bpm=72.0)
    )

    # Strict monotonicity and exact round-trip beat -> seconds -> beat
    prev_t = -1.0
    for step in range(0, 49):
        b = step * 0.25
        t = curve.beat_to_seconds(b)
        assert t > prev_t
        prev_t = t
        assert curve.seconds_to_beat(t) == pytest.approx(b, abs=1e-8)

    # Fermata at beat 7 holds the chord on beat 7 (beat 7..8 duration includes +0.50s)
    t7_start, t7_end = curve.span_seconds(7.0, 8.0)
    t6_start, t6_end = curve.span_seconds(6.0, 7.0)
    assert (t7_end - t7_start) > (t6_end - t6_start) + 0.45

    # Caesura at beat 8 produces an exact 0.35s silent breath between end of m.2 and start of m.3
    t8_attack = curve.beat_to_seconds(8.0, side="right")
    assert (t8_attack - t7_end) == pytest.approx(0.35, abs=1e-9)

    # Accelerando beats 8..12 get progressively faster
    d8 = curve.beat_to_seconds(9.0) - curve.beat_to_seconds(8.0)
    d11 = curve.beat_to_seconds(12.0) - curve.beat_to_seconds(11.0)
    assert d11 < d8

    # 3. External anchors
    anchors = TempoMap.from_anchors([(0, 0.0), (4, 4.2), (8, 9.6), (12, 13.8)])
    assert anchors.beat_to_seconds(2) == pytest.approx(2.1, abs=1e-12)
    assert anchors.beat_to_seconds(6) == pytest.approx(6.9, abs=1e-12)
    assert anchors.seconds_to_beat(6.9) == pytest.approx(6.0, abs=1e-12)
    assert anchors.bpm_at(5) == pytest.approx(60.0 * 4.0 / 5.4, rel=1e-6)

    with pytest.raises(LilyPondError):
        TempoMap.from_anchors([(0, 0.0), (4, 3.0), (4, 6.0)])  # non-increasing beat
    with pytest.raises(LilyPondError):
        TempoMap.from_anchors([(0, 0.0), (4, 3.0), (8, 2.5)])  # non-increasing time
    with pytest.raises(LilyPondError):
        TempoMap.constant(0.0)


def test_timeline_with_ritardando_and_frame_locked_drift():
    # 8 quarter notes: Measure 1 (beats 0..4) steady 60 BPM, Measure 2 (beats 4..8) rit. 60 -> 34 BPM + caesura
    events = tuple(
        NoteEvent(
            id=f"n-{i}",
            pitch="C4",
            onset_beats=float(i),
            duration_beats=1.0,
            measure=1 if i < 4 else 2,
            onset=Fraction(i, 4),
            duration=Fraction(1, 4),
        )
        for i in range(8)
    )
    tm = (
        TempoMap.constant(60.0)
        .with_ramp(4, 8, target_bpm=34.0)
        .with_fermata(7, extra_seconds=0.4)
    )
    tl = ScoreTimeline.from_events(events, tempo_map=tm)

    durs = [item.duration_seconds for item in tl.schedule]
    # Measure 1 constant 1.0s per beat
    for d in durs[:4]:
        assert d == pytest.approx(1.0, abs=1e-6)
    # Measure 2 beats grow strictly longer across rit. + fermata
    assert durs[4] > 1.0
    assert durs[5] > durs[4]
    assert durs[6] > durs[5]
    assert durs[7] > durs[6] + 0.35

    # Frame-locked clock keeps drift <= 1 frame at 15, 30, and 60 fps
    step_times = [s.time_seconds for s in tl.steps]
    for fps in (15.0, 30.0, 60.0):
        max_drift, final_t = simulate_frame_locked_clock(step_times, tl.end_seconds, fps)
        assert max_drift <= (1.0 / fps) + 1e-6
        assert abs(final_t - tl.end_seconds) <= (1.0 / fps) + 1e-6


# ---------------------------------------------------------------------------
# Expressive audio timbre tests (pure NumPy)
# ---------------------------------------------------------------------------


def test_timbre_profiles_no_clipping_tie_sustain_and_spectral_brightness(tmp_path: Path):
    assert {"pure", "piano_warm", "harpsichord"} <= set(AVAILABLE_TIMBRES)

    # 1. Dense 10-note chord in ff: no NaN/Inf, no clipping
    pitches = ("C2", "G2", "C3", "Eb3", "G3", "C4", "Eb4", "G4", "C5", "Eb5")
    dense_events = tuple(
        NoteEvent(id=f"c-{i}", pitch=p, onset_beats=0.0, duration_beats=2.0, measure=1)
        for i, p in enumerate(pitches)
    )
    ff_dyn = (DynamicEvent(text="ff", onset_beats=0.0, measure=1),)
    sched_dense = make_note_schedule(
        dense_events, lead_in_seconds=0.0, seconds_per_beat=0.6, polyphonic=True, tuning="just"
    )
    for timbre in ("piano_warm", "harpsichord"):
        wav = synthesize_scheduled_notes(
            tmp_path / f"dense_{timbre}.wav",
            sched_dense,
            include_low_c_intro=False,
            dynamics=ff_dyn,
            timbre=timbre,
        )
        _, audio = _read_wav_float(wav)
        assert len(audio) > 0
        assert np.all(np.isfinite(audio))
        assert float(np.max(np.abs(audio))) <= 1.0
        assert float(np.max(np.abs(audio))) > 0.5

    # 2. Tie sustain continuity (no re-attack spike across tie boundary at t=0.6s)
    tied_events = (
        NoteEvent(id="t-1", pitch="C4", onset_beats=0.0, duration_beats=1.0, measure=1),
        NoteEvent(
            id="t-2", pitch="C4", onset_beats=1.0, duration_beats=1.0, measure=1,
            tie_from="t-1", is_tied_continuation=True,
        ),
    )
    sched_tied = make_note_schedule(
        tied_events, lead_in_seconds=0.0, seconds_per_beat=0.6, polyphonic=True, tuning="just"
    )
    wav_tied = synthesize_scheduled_notes(
        tmp_path / "tied_piano.wav",
        sched_tied,
        include_low_c_intro=False,
        timbre="piano_warm",
    )
    sr, y_tied = _read_wav_float(wav_tied)
    # RMS right after tie boundary (0.60..0.68s) must not jump above RMS right before (0.50..0.58s)
    rms_before = float(np.sqrt(np.mean(y_tied[int(0.50 * sr):int(0.58 * sr)] ** 2)))
    rms_after = float(np.sqrt(np.mean(y_tied[int(0.60 * sr):int(0.68 * sr)] ** 2)))
    assert rms_after <= rms_before * 1.05

    # 3. Spectral brightness difference in piano_warm: ff has stronger upper harmonics than p
    solo = (NoteEvent(id="s-1", pitch="C4", onset_beats=0.0, duration_beats=1.5, measure=1),)
    sched_solo = make_note_schedule(
        solo, lead_in_seconds=0.0, seconds_per_beat=1.0, polyphonic=True, tuning="just"
    )

    def _upper_harmonic_ratio(wav_path: Path) -> float:
        sr_w, y = _read_wav_float(wav_path)
        win = y[int(0.05 * sr_w):int(0.65 * sr_w)] * np.hanning(int(0.60 * sr_w))
        mag = np.abs(np.fft.rfft(win))
        freqs = np.fft.rfftfreq(len(win), 1.0 / sr_w)
        f0 = sched_solo[0].frequency_hz
        fund_e = float(np.sum(mag[(freqs >= f0 * 0.7) & (freqs <= f0 * 1.4)] ** 2))
        upper_e = float(np.sum(mag[freqs >= f0 * 2.5] ** 2))
        return upper_e / max(fund_e, 1e-12)

    wav_ff = synthesize_scheduled_notes(
        tmp_path / "solo_ff.wav",
        sched_solo,
        include_low_c_intro=False,
        dynamics=(DynamicEvent(text="ff", onset_beats=0.0, measure=1),),
        timbre="piano_warm",
    )
    wav_p = synthesize_scheduled_notes(
        tmp_path / "solo_p.wav",
        sched_solo,
        include_low_c_intro=False,
        dynamics=(DynamicEvent(text="p", onset_beats=0.0, measure=1),),
        timbre="piano_warm",
    )
    wav_harp = synthesize_scheduled_notes(
        tmp_path / "solo_harp.wav",
        sched_solo,
        include_low_c_intro=False,
        timbre="harpsichord",
    )
    wav_pure = synthesize_scheduled_notes(
        tmp_path / "solo_pure.wav",
        sched_solo,
        include_low_c_intro=False,
        timbre="pure",
    )
    assert _upper_harmonic_ratio(wav_ff) > _upper_harmonic_ratio(wav_p) * 1.4
    assert _upper_harmonic_ratio(wav_harp) > _upper_harmonic_ratio(wav_pure) * 2.0


# ---------------------------------------------------------------------------
# Manim ScoreCamera integration tests
# ---------------------------------------------------------------------------


def _has_lilypond() -> bool:
    env_lp = os.environ.get("MUSNIM_LILYPOND")
    if env_lp and Path(env_lp.strip().strip("'\"")).exists():
        return True
    return shutil.which("lilypond") is not None


def test_score_camera_framing_aspect_ratio_and_reset():
    pytest.importorskip("manim")
    if not _has_lilypond() or not CHOPIN_LY.exists():
        pytest.skip("LilyPond o partitura de Chopin no disponible en este entorno")

    from manim import MovingCameraScene, Scene

    from musnim import LilyPondRenderer, ScoreCamera
    from musnim.score_drawing_mobject import DrawingScore
    from musnim.semantic_notes import matched_svg_notes

    # Plain Scene without camera.frame must raise LilyPondError cleanly
    plain = Scene()
    with pytest.raises(LilyPondError, match="MovingCameraScene"):
        ScoreCamera(plain)

    art = LilyPondRenderer().render_score(
        CHOPIN_LY, CHOPIN_LY.parents[1] / "_build" / "lilypond"
    )
    events = tuple(e for e, _ in matched_svg_notes(art.svg, art.events_json))
    score = DrawingScore(art.svg)
    score.scale_to_fit_width(11.6)

    class _TestCamScene(MovingCameraScene):
        def construct(self):
            pass

    scene = _TestCamScene()
    cam = ScoreCamera(scene, min_width=3.5, default_padding=0.40)
    home_w = cam.home_width
    home_c = cam.home_center

    # System 1 target zooms closer than full frame & respects 16:9 aspect ratio
    c1, w1 = cam.compute_target(cam._system_mobjects(score, 1))
    assert cam.min_width <= w1 < home_w
    assert float(c1[1]) > 0.0  # System 1 sits in the upper half of the score

    # System 2 target centers lower than System 1
    c2, w2 = cam.compute_target(cam._system_mobjects(score, 2))
    assert cam.min_width <= w2 < home_w
    assert float(c2[1]) < float(c1[1])

    # Apply focus_selection animation directly on frame and verify aspect ratio + reset
    sel_m4 = score.select(events).by_measures(4, 4)
    anim = cam.focus_selection_animation(score, sel_m4, padding=0.35, run_time=0.5)
    anim.begin()
    anim.interpolate(1.0)
    anim.finish()
    assert cam.min_width <= float(cam.frame.width) <= home_w
    assert (float(cam.frame.width) / float(cam.frame.height)) == pytest.approx(
        cam.aspect_ratio, rel=1e-4
    )

    reset_anim = cam.reset_animation(run_time=0.5)
    reset_anim.begin()
    reset_anim.interpolate(1.0)
    reset_anim.finish()
    assert float(cam.frame.width) == pytest.approx(home_w, abs=1e-5)
    assert float(np.linalg.norm(cam.frame.get_center() - home_c)) < 1e-5
