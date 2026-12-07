"""Presto stress tests: high-speed clock lock, repeated-note re-articulation, harpsichord bursts, and Scarlatti K. 141."""
from __future__ import annotations

from fractions import Fraction
from pathlib import Path
import shutil
import wave

import numpy as np
import pytest

from musnim import (
    ActivePitchState,
    LilyPondRenderer,
    ScoreTimeline,
    TempoMap,
    active_pitch_state_from_step,
    frame_locked_step_budget,
    simulate_frame_locked_clock,
)
from musnim.note_event_audio import synthesize_scheduled_notes
from musnim.semantic_notes import NoteEvent

REPO_ROOT = Path(__file__).resolve().parents[3]
SCARLATTI_LY = (
    REPO_ROOT
    / "projects"
    / "studies"
    / "scarlatti_k141"
    / "score"
    / "scarlatti_k141_mm1_18.ly"
)


def _make_repeated_sixteenth_events(
    count: int = 128,
    pitches: tuple[str, ...] = ("D5",),
) -> tuple[NoteEvent, ...]:
    events: list[NoteEvent] = []
    for idx in range(count):
        onset = Fraction(idx, 16)
        dur = Fraction(1, 16)
        pitch = pitches[idx % len(pitches)]
        measure = (idx // 6) + 1
        events.append(
            NoteEvent(
                id=f"n{idx + 1}",
                pitch=pitch,
                onset_beats=float(onset * 4),
                duration_beats=float(dur * 4),
                onset=onset,
                duration=dur,
                measure=measure,
                staff="rh",
                voice="right",
            )
        )
    return tuple(events)


# ---------------------------------------------------------------------------
# 1. Pure-Python Presto clock & budget stress tests (CI-safe, no Manim)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("fps", [30.0, 60.0])
@pytest.mark.parametrize("qbpm", [162.0, 200.0])
def test_presto_clock_128_sixteenths_zero_drift(fps: float, qbpm: float) -> None:
    """128+ consecutive Presto sixteenths stay locked within 1 frame at 30 and 60 fps."""
    events = _make_repeated_sixteenth_events(count=132, pitches=("D5", "F5", "E5", "D5"))
    tmap = TempoMap.constant(qbpm)
    timeline = ScoreTimeline.from_events(events, tempo_map=tmap)
    step_times = [s.time_seconds for s in timeline.steps]

    # Every individual step budget produces a strictly positive anim_dur
    rendered = 0.0
    for idx, t in enumerate(step_times):
        nxt = step_times[idx + 1] if idx + 1 < len(step_times) else timeline.end_seconds
        wait_before, anim_dur = frame_locked_step_budget(t, nxt, rendered, fps)
        assert anim_dur >= (1.0 / fps) - 1e-9
        if wait_before > 0.0:
            rendered += max(1, round(wait_before * fps)) / fps
        if nxt > t + 1e-6:
            rendered += max(1, round(anim_dur * fps)) / fps

    max_drift, final_time = simulate_frame_locked_clock(
        step_times, timeline.end_seconds, fps=fps
    )
    assert max_drift <= (1.0 / fps) + 1e-6
    assert abs(final_time - timeline.end_seconds) <= (1.0 / fps) + 1e-6


# ---------------------------------------------------------------------------
# 2. Pure-Python ActivePitchState repeated-note re-articulation vs tied sustain
# ---------------------------------------------------------------------------


def test_active_pitch_state_distinguishes_retriggers_from_ties() -> None:
    """Consecutive repeated attacks increment retrigger_counts; ties stay in sustained_midis."""
    # Six consecutive D5 sixteenths (m. 1 of Scarlatti K. 141) + switch to F5
    repeated = list(_make_repeated_sixteenth_events(count=6, pitches=("D5",)))
    repeated.append(
        NoteEvent(
            id="n7",
            pitch="F5",
            onset_beats=1.5,
            duration_beats=0.25,
            onset=Fraction(6, 16),
            duration=Fraction(1, 16),
            measure=2,
            staff="rh",
            voice="right",
        )
    )
    timeline = ScoreTimeline.from_events(repeated, tempo_map=TempoMap.constant(162.0))

    prev_midis: frozenset[int] = frozenset()
    prev_counts: dict[int, int] = {}
    observed_states: list[ActivePitchState] = []
    for step in timeline.steps:
        if not step.attacks:
            continue
        st = active_pitch_state_from_step(
            step,
            timeline=timeline,
            previous_midis=prev_midis,
            previous_retrigger_counts=prev_counts,
        )
        observed_states.append(st)
        prev_midis = st.active_midis
        prev_counts = dict(st.retrigger_counts)

    assert len(observed_states) == 7
    # Attack 1 on D5 (MIDI 74): fresh attack, not retriggered
    assert 74 in observed_states[0].attack_midis
    assert 74 not in observed_states[0].retriggered_midis
    assert observed_states[0].retrigger_counts[74] == 1

    # Attacks 2..6 on D5: every single one marked retriggered with count 2..6
    for i in range(1, 6):
        st = observed_states[i]
        assert 74 in st.attack_midis
        assert 74 in st.retriggered_midis
        assert st.retrigger_counts[74] == i + 1

    # Attack 7 switches to F5 (MIDI 77): fresh attack, not retriggered
    assert 77 in observed_states[6].attack_midis
    assert 77 not in observed_states[6].retriggered_midis
    assert observed_states[6].retrigger_counts[77] == 1

    # Now test a sustained / tied note alongside a moving voice: NOT retriggered
    tied_events = (
        NoteEvent(
            id="t1",
            pitch="D3",
            onset_beats=0.0,
            duration_beats=1.0,
            onset=Fraction(0, 1),
            duration=Fraction(1, 4),
            measure=1,
            staff="lh",
            voice="left",
        ),
        NoteEvent(
            id="m1",
            pitch="A4",
            onset_beats=0.0,
            duration_beats=0.5,
            onset=Fraction(0, 1),
            duration=Fraction(1, 8),
            measure=1,
            staff="rh",
            voice="right",
        ),
        NoteEvent(
            id="m2",
            pitch="B4",
            onset_beats=0.5,
            duration_beats=0.5,
            onset=Fraction(1, 8),
            duration=Fraction(1, 8),
            measure=1,
            staff="rh",
            voice="right",
        ),
    )
    tl_tied = ScoreTimeline.from_events(tied_events, tempo_map=TempoMap.constant(120.0))
    st0 = active_pitch_state_from_step(tl_tied.steps[0], timeline=tl_tied)
    st1 = active_pitch_state_from_step(
        tl_tied.steps[1],
        timeline=tl_tied,
        previous_midis=st0.active_midis,
        previous_retrigger_counts=st0.retrigger_counts,
    )
    # D3 (MIDI 50) is sustained, NOT attacked or retriggered at step 1
    assert 50 in st1.sustained_midis
    assert 50 not in st1.attack_midis
    assert 50 not in st1.retriggered_midis
    # B4 (MIDI 71) is freshly attacked
    assert 71 in st1.attack_midis
    assert 71 not in st1.retriggered_midis


# ---------------------------------------------------------------------------
# 3. Pure-Python harpsichord rapid-burst audio stress (no clicks / DC / clipping)
# ---------------------------------------------------------------------------


def test_harpsichord_presto_burst_audio_clean_and_articulated(tmp_path: Path) -> None:
    """Harpsichord rapid repeated 16ths + 5-note acciaccatura chords stay click-free and articulated."""
    events: list[NoteEvent] = list(_make_repeated_sixteenth_events(count=18, pitches=("D5",)))
    # Add 5-note Spanish acciaccatura downbeats (m. 1, m. 2, m. 3)
    for bar_idx, chord in enumerate(
        (
            ("D3", "F3", "A3", "D4"),
            ("Bb2", "C#3", "D3", "G3"),
            ("A2", "C#3", "E3", "A3"),
        )
    ):
        onset = Fraction(bar_idx * 6, 16)
        for p_idx, pitch in enumerate(chord):
            events.append(
                NoteEvent(
                    id=f"lh_{bar_idx}_{p_idx}",
                    pitch=pitch,
                    onset_beats=float(onset * 4),
                    duration_beats=0.5,
                    onset=onset,
                    duration=Fraction(1, 8),
                    measure=bar_idx + 1,
                    staff="lh",
                    voice="left",
                )
            )

    tl = ScoreTimeline.from_events(events, tempo_map=TempoMap.constant(162.0))
    wav_path = tmp_path / "scarlatti_presto_stress.wav"
    synthesize_scheduled_notes(
        wav_path,
        tl.schedule,
        sample_rate=44100,
        include_low_c_intro=False,
        timbre="harpsichord",
    )

    assert wav_path.is_file()
    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate()
        nframes = wf.getnframes()
        raw = wf.readframes(nframes)
    assert sr == 44100
    samples = np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32767.0
    assert np.all(np.isfinite(samples))
    peak = float(np.max(np.abs(samples)))
    dc = abs(float(np.mean(samples)))
    assert 0.30 <= peak <= 1.0
    assert dc < 2e-3

    # Verify micro-articulation separation on repeated solo D5 attacks (beats 2..5 of bar 1)
    # Note indices 2, 3, 4, 5 have solo D5 (LH rests)
    step_sec = 60.0 / 162.0 / 4.0  # 0.09259 s
    articulated = 0
    for idx in (2, 3, 4, 5):
        t0 = idx * step_sec
        gap_start = int((t0 - 0.004) * sr)
        gap_end = int(t0 * sr)
        atk_end = int((t0 + 0.020) * sr)
        gap_rms = float(np.sqrt(np.mean(samples[gap_start:gap_end] ** 2)))
        atk_rms = float(np.sqrt(np.mean(samples[gap_end:atk_end] ** 2)))
        if atk_rms > gap_rms * 2.0:
            articulated += 1
    assert articulated == 4


# ---------------------------------------------------------------------------
# 4. Manim + LilyPond integration stress tests (skipped if Manim/LilyPond absent)
# ---------------------------------------------------------------------------


def _has_manim() -> bool:
    try:
        import manim  # noqa: F401

        return True
    except Exception:
        return False


@pytest.mark.skipif(not _has_manim(), reason="Manim not installed")
def test_keyboard_retrigger_pulse_alternates_color_on_repeated_notes() -> None:
    """PianoKeyboardView visibly alternates fill color on every consecutive repeated note."""
    from musnim import PianoKeyboardView

    events = _make_repeated_sixteenth_events(count=6, pitches=("D5",))
    tl = ScoreTimeline.from_events(events, tempo_map=TempoMap.constant(162.0))
    kb = PianoKeyboardView(
        low="C4",
        high="C6",
        staff_colors={"rh": "#E8B954"},
    )

    prev_midis: frozenset[int] = frozenset()
    prev_counts: dict[int, int] = {}
    hex_colors: list[str] = []
    for step in tl.steps:
        if not step.attacks:
            continue
        st = active_pitch_state_from_step(
            step,
            timeline=tl,
            previous_midis=prev_midis,
            previous_retrigger_counts=prev_counts,
        )
        kb.update_from_state(st)
        key_mob = kb.key_mobject("D5")
        hex_colors.append(key_mob.get_fill_color().to_hex().upper())
        if len(hex_colors) >= 2:
            assert 74 in kb.retriggered_midis
        prev_midis = st.active_midis
        prev_counts = dict(st.retrigger_counts)

    assert len(hex_colors) == 6
    # Every consecutive repeated attack MUST change key color visibly
    for i in range(1, len(hex_colors)):
        assert hex_colors[i] != hex_colors[i - 1], (
            f"Repeated attack #{i + 1} did not visually alternate color: {hex_colors}"
        )


@pytest.mark.skipif(not _has_manim(), reason="Manim not installed")
@pytest.mark.parametrize("budget", [1.0 / 60.0, 1.0 / 30.0, 0.09])
def test_calligraphic_draw_presto_budget_restores_exact_style(budget: float) -> None:
    """calligraphic_draw degrades gracefully on 1-3 frame Presto budgets and restores exact style."""
    from manim import Circle
    from musnim.writing import calligraphic_draw, capture_leaf_style

    dot = Circle(radius=0.12)
    dot.set_fill(color="#F4EFE4", opacity=1.0)
    dot.set_stroke(color="#F4EFE4", width=0.4, opacity=1.0)
    cache = {id(dot): capture_leaf_style(dot)}

    anim = calligraphic_draw(
        dot,
        role="notehead",
        target_color="#E8B954",
        style_cache=cache,
        run_time=budget,
    )
    anim.begin()
    anim.interpolate(0.0)
    anim.interpolate(0.5)
    anim.interpolate(1.0)
    anim.finish()

    assert dot.get_fill_opacity() == pytest.approx(1.0, abs=1e-4)
    assert dot.get_stroke_width() == pytest.approx(0.4, abs=1e-4)


@pytest.mark.skipif(
    (not _has_manim()) or (shutil.which("lilypond") is None) or (not SCARLATTI_LY.is_file()),
    reason="Manim, LilyPond, or Scarlatti K. 141 score not available",
)
@pytest.mark.parametrize("fps", [30, 60])
def test_scarlatti_k141_score_player_presto_draw_mode(tmp_path: Path, fps: int) -> None:
    """ScorePlayer(mode='draw') runs Scarlatti K. 141 mm. 1-2 at Presto speed cleanly at 30 and 60 fps."""
    from manim import Scene, tempconfig
    from musnim import PianoKeyboardView, ScorePlayer
    from musnim.score_drawing_mobject import DrawingScore
    from musnim.semantic_notes import matched_svg_notes, read_dynamic_events, read_rest_events

    artifacts = LilyPondRenderer().render_score(SCARLATTI_LY, tmp_path / "lp")
    assert artifacts.events_json is not None
    events = tuple(e for e, _ in matched_svg_notes(artifacts.svg, artifacts.events_json))
    rests = read_rest_events(artifacts.events_json)
    dynamics = read_dynamic_events(artifacts.events_json)

    with tempconfig(
        {
            "frame_rate": fps,
            "pixel_width": 320,
            "pixel_height": 180,
            "dry_run": True,
            "disable_caching": True,
        }
    ):
        scene = Scene()
        score = DrawingScore(artifacts.svg)
        score.scale_to_fit_width(12.0)
        kb = PianoKeyboardView(
            low="C2",
            high="E6",
            staff_colors={"rh": "#E8B954", "lh": "#E05A47"},
        )
        scene.add(kb)

        player = ScorePlayer(
            scene,
            score,
            events,
            rests=rests,
            dynamics=dynamics,
            tempo_map=TempoMap.constant(162.0),
            timbre="harpsichord",
            staff_colors={"rh": "#E8B954", "lh": "#E05A47"},
        )
        timeline = player.play(
            start_measure=1,
            end_measure=2,
            mode="draw",
            views=[kb],
            show_playhead=True,
            play_audio=False,
        )

        # Every notehead leaf in mm. 1-2 must end fully opaque and restored
        m12_events = [e for e in player.events if e.measure in (1, 2)]
        assert len(m12_events) == 20  # 12 RH sixteenths + 8 LH chord notes
        for ev in m12_events:
            head = score.note(ev.id)
            leaves = head.family_members_with_points()
            assert leaves, f"Empty geometry for note {ev.id}"
            for leaf in leaves:
                assert leaf.get_fill_opacity() == pytest.approx(1.0, abs=1e-3)

        # Timeline completed in Presto duration (~1.111s for 2 bars of 3/8 @ 162 qBPM)
        assert timeline.duration_seconds == pytest.approx(10.0 / 9.0, abs=1e-3)
        # Renderer time closely tracks timeline end + Playhead FadeOut (0.20s)
        expected_end = timeline.end_seconds + 0.20
        assert abs(float(scene.renderer.time) - expected_end) <= (3.0 / fps) + 0.05
