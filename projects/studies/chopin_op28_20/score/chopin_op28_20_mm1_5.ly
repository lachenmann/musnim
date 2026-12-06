\version "2.26.0"
\pointAndClickOff
\include "musnim.ily"
% Frédéric Chopin (1810-1849): Prelude in C minor, Op. 28, No. 20, mm. 1-5.
% Public domain study for Musnim Layer B (issue #4): KeySignature (3 flats),
% dense block chords, dotted rhythms, Hairpins, MetronomeMark ("Largo"),
% TextScript ("rit."), BarNumbers (\musnimBarNumbers), and ff -> p contrast.
% Events, dynamics, and marks JSON are 100% auto-extracted by musnim.ily.

\header {
  title = ##f
  subtitle = ##f
  composer = ##f
  tagline = ##f
}
\paper {
  #(set-paper-size "a5landscape")
  indent = 0\mm
  ragged-right = ##f
  system-system-spacing.basic-distance = #14
}

\score {
  \new PianoStaff <<
    \new Staff = "rh" {
      \clef treble
      \key c \minor
      \numericTimeSignature
      \time 4/4
      \override Score.BarNumber.break-visibility = ##(#f #t #t)
      \tempo "Largo" 4 = 48
      \new Voice = "right" {
        % Measure 1: ff — Cm -> Fm -> G7 (dotted-8th + 16th) -> Cm
        <g c' ees' g'>4\ff
        <aes c' f' aes'>4
        <g b d' g'>8.
        <g b d' f'>16
        <g c' ees'>4 |
        % Measure 2: Ab -> Db -> Eb7 -> Ab (with crescendo hairpin)
        <ees aes c' ees'>4\<
        <f aes des' f'>4
        <g bes ees'>8.
        <g bes des'>16
        <ees aes c'>4\! |
        % Measure 3: G -> Cm -> D7 -> G
        <g b d' g'>4
        <g c' ees' g'>4
        <a c' d' fis'>8.
        <a c' d' g'>16
        <g b d' g'>4 |
        \break
        % Measure 4: decrescendo + rit. into dominant half-cadence
        <g b d' g'>4\>
        <g c' ees' g'>4_"rit."
        <a c' d' fis'>4
        <g b d' g'>4\! |
        % Measure 5: hushed p return of the C minor theme
        <g c' ees' g'>4\p
        <aes c' f' aes'>4
        <g b d' g'>8.
        <g b d' f'>16
        <g c' ees'>4 \bar "||"
      }
    }
    \new Staff = "lh" {
      \clef bass
      \key c \minor
      \numericTimeSignature
      \time 4/4
      \new Voice = "left" {
        % Measure 1
        <c, c>4 <f,, f,>4 <g,, g,>4 <c, c>4 |
        % Measure 2
        <aes,, aes,>4 <des, des>4 <ees, ees>4 <aes,, aes,>4 |
        % Measure 3
        <g,, g,>4 <c, c>4 <d, d>4 <g,, g,>4 |
        \break
        % Measure 4
        <g,, g,>4 <c, c>4 <d, d>4 <g,, g,>4 |
        % Measure 5
        <c, c>4 <f,, f,>4 <g,, g,>4 <c, c>4 \bar "||"
      }
    }
  >>
  \musnimBarNumbers
}
