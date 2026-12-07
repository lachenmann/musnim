\version "2.24.0"

% Domenico Scarlatti (1685–1757)
% Sonata in D minor, K. 141 (L. 422), mm. 1–18 — Public domain (Urtext).
% Presto stress-test laboratory for musnim: rapid repeated 16th-note bursts,
% Spanish acciaccatura chords, terraced baroque dynamics, and 3 balanced systems.

\include "musnim.ily"

#(set-global-staff-size 18.5)

\header {
  tagline = ##f
}

\paper {
  #(set-paper-size "a4landscape")
  indent = 0\mm
  short-indent = 0\mm
  top-margin = 4\mm
  bottom-margin = 4\mm
  left-margin = 5\mm
  right-margin = 5\mm
  system-system-spacing.basic-distance = #11
  system-system-spacing.padding = #2.5
  ragged-last = ##f
  ragged-bottom = ##t
  oddHeaderMarkup = ##f
  evenHeaderMarkup = ##f
  oddFooterMarkup = ##f
  evenFooterMarkup = ##f
}

global = {
  \key d \minor
  \time 3/8
  \set Score.beamExceptions = #'()
  \set Score.baseMoment = #(ly:make-moment 3/8)
  \set Score.beatStructure = 1
}

rh = \relative c'' {
  \global
  \tempo "Allegro"
  % System 1: mm. 1–6 (repeated-note bursts in upper register)
  d16\f d d d d d |
  f16 f f f f f |
  e16 e e e e e |
  d16 d d d d d |
  e16 e e e e e |
  a16 a a a a a | \break

  % System 2: mm. 7–12 (cascading 16th-note descent into lower-octave terrace echo)
  d16( bes a g f e |
  f16 g a d, e cis |
  d16 bes a g f e |
  d16)\mf d d d d d |
  f16 f f f f f |
  e16 e e e e e | \break

  % System 3: mm. 13–18 (lower-register bursts + authentic D-minor tonic cadence)
  d16 d d d d d |
  e16 e e e e e |
  a16 a a a a a |
  d16(\f bes a g f e |
  f16 g a d, e cis |
  d4.) |
  \bar "|."
}

lh = {
  \global
  % System 1: mm. 1–6
  <d f a d'>8-. r8 r8 |
  <d f a d'>8-. r8 r8 |
  <a, cis e a>8-. r8 r8 |
  <bes, cis d g>8-. r8 r8 |
  <a, cis e a>8-. r8 r8 |
  <f, a, d>8-. r8 r8 | \break

  % System 2: mm. 7–12
  <g, bes, d g>8-. r8 r8 |
  <a, d f>4 <a, e g>8 |
  d4. |
  <d, f, a, d>8-. r8 r8 |
  <d, f, a, d>8-. r8 r8 |
  <a, cis e a>8-. r8 r8 | \break

  % System 3: mm. 13–18
  <bes, cis d g>8-. r8 r8 |
  <a, cis e a>8-. r8 r8 |
  <f, a, d>8-. r8 r8 |
  <g, bes, d g>8-. r8 r8 |
  <a, d f>4 <a, e g>8 |
  <d, d>4. |
  \bar "|."
}

\score {
  \new PianoStaff <<
    \new Staff = "rh" { \clef treble \new Voice = "right" \rh }
    \new Staff = "lh" { \clef bass \new Voice = "left" \lh }
  >>
  \layout {
    \musnimBarNumbers
    \context {
      \PianoStaff
      \override StaffGrouper.staff-staff-spacing.basic-distance = #9
    }
    \context {
      \Score
      \override SpacingSpanner.common-shortest-duration = #(ly:make-moment 1/16)
    }
  }
}
