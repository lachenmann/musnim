\version "2.26.0"
\pointAndClickOff
\include "musnim.ily"
% Johann Sebastian Bach (1685-1750): Two-Part Invention No. 1 in C major, BWV 772, mm. 1-4.
% Public domain (1723 autograph / Bach-Gesellschaft Ausgabe, Band 3).
% Events JSON is extracted 100% automatically by musnim.ily; only four optional
% \musnimAlias markers name the thematic subject/inversion entries.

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
  system-system-spacing.basic-distance = #13
}

\score {
  \new PianoStaff <<
    \new Staff = "rh" {
      \clef treble
      \key c \major
      \numericTimeSignature
      \time 4/4
      \new Voice = "right" {
        % Measure 1: subject on C + detached eighth-note countersubject
        r16 \musnimAlias #"sujeto-rh-do" c'16 d'16 e'16
        f'16 d'16 e'16 c'16
        g'8\noBeam c''8\noBeam b'8\noBeam c''8\noBeam |
        % Measure 2: subject transposed to G + detached eighth-note countersubject
        d''16 \musnimAlias #"sujeto-rh-sol" g'16 a'16 b'16
        c''16 a'16 b'16 g'16
        d''8\noBeam g''8\noBeam f''8\noBeam g''8\noBeam |
        \break
        % Measure 3: descending inversion sequence (with A5 ledger lines)
        e''16 \musnimAlias #"inversion-rh" a''16 g''16 f''16
        e''16 g''16 f''16 a''16
        g''16 f''16 e''16 d''16
        c''16 e''16 d''16 f''16 |
        % Measure 4: sequence continues toward G major (with F#4 accidental)
        e''16 d''16 c''16 b'16
        a'16 c''16 b'16 d''16
        c''16 b'16 a'16 g'16
        fis'16 a'16 g'16 b'16 |
      }
    }
    \new Staff = "lh" {
      \clef bass
      \key c \major
      \numericTimeSignature
      \time 4/4
      \new Voice = "left" {
        % Measure 1: half rest + subject imitation at the lower octave
        r2
        r16 \musnimAlias #"sujeto-lh-do" c16 d16 e16
        f16 d16 e16 c16 |
        % Measure 2: cadence figure + quarter rest + subject on G (C4 ledger)
        g8 g,8 r4
        r16 g16 a16 b16
        c'16 a16 b16 g16 |
        \break
        % Measure 3: stepping bass (C4, D4, E4 ledger lines above bass staff)
        c'8 b8 c'8 d'8
        e'8 g8 a8 b8 |
        % Measure 4: sequential bass in parallel 10ths
        c'8 e8 f8 g8
        a8 c8 d8 e8 |
      }
    }
  >>
  \musnimLayout
}
