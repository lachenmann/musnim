\version "2.26.0"
\pointAndClickOff
\include "musnim.ily"
% M3.2 polyphonic laboratory: chords, two voices on one staff, two staves
% (PianoStaff), two systems (\break), accidentals, stemless whole notes,
% and multiple ledger lines above and below both staves.
% Didactic harmonic study for ZAR-001; not a literal Strauss transcription.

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
  \new PianoStaff \with { \musnimGroup } <<
    \new Staff = "rh" \with { \musnimStaff #"rh" } {
      \clef treble
      \numericTimeSignature
      \time 4/4
      <<
        \new Voice = "soprano" \with { \musnimVoice #"rh" #"soprano" } {
          \voiceOne
          % System 1, Measure 1: G4 -> C5 -> <G5 C6>
          \musnimNote #"s-1" #"rh" #"soprano" g'4
          \musnimNote #"s-2" #"rh" #"soprano" c''4
          <\musnimNote #"s-3" #"rh" #"soprano" g''
           \musnimNote #"s-4" #"rh" #"soprano" c'''>2
          \break
          % System 2, Measure 2: <Eb5 C6> (C minor) -> <G5 B5> (G major)
          <\musnimNote #"s-5" #"rh" #"soprano" ees''
           \musnimNote #"s-6" #"rh" #"soprano" c'''>2
          <\musnimNote #"s-7" #"rh" #"soprano" g''
           \musnimNote #"s-8" #"rh" #"soprano" b''>2
          % System 2, Measure 3: <E5 C6> whole-note chord (stemless)
          <\musnimNote #"s-9" #"rh" #"soprano" e''
           \musnimNote #"s-10" #"rh" #"soprano" c'''>1
          \bar "||"
        }
        \new Voice = "alto" \with { \musnimVoice #"rh" #"alto" } {
          \voiceTwo
          % System 1, Measure 1: C4 (1 ledger below) -> C4 (1 ledger below)
          \musnimNote #"a-1" #"rh" #"alto" c'2
          \musnimNote #"a-2" #"rh" #"alto" c'2
          \break
          % System 2, Measure 2: G3 (2 ledgers below) -> B3 (1 ledger below)
          \musnimNote #"a-3" #"rh" #"alto" g2
          \musnimNote #"a-4" #"rh" #"alto" b2
          % System 2, Measure 3: C4 whole note (1 ledger below, stemless)
          \musnimNote #"a-5" #"rh" #"alto" c'1
        }
      >>
    }
    \new Staff = "lh" \with { \musnimStaff #"lh" } {
      \clef bass
      \numericTimeSignature
      \time 4/4
      \new Voice = "bass" \with { \musnimVoice #"lh" #"bass" } {
        % System 1, Measure 1: <C2 C3> (C2 = 2 ledgers below) -> E4 (2 ledgers above)
        <\musnimNote #"b-1" #"lh" #"bass" c,
         \musnimNote #"b-2" #"lh" #"bass" c>2
        \musnimNote #"b-3" #"lh" #"bass" e'2
        \break
        % System 2, Measure 2: C2 (2 ledgers below) -> G2 (0 ledgers)
        \musnimNote #"b-4" #"lh" #"bass" c,2
        \musnimNote #"b-5" #"lh" #"bass" g,2
        % System 2, Measure 3: <C2 C3> whole-note chord (stemless)
        <\musnimNote #"b-6" #"lh" #"bass" c,
         \musnimNote #"b-7" #"lh" #"bass" c>1
        \bar "||"
      }
    }
  >>
  \musnimLayout
}
