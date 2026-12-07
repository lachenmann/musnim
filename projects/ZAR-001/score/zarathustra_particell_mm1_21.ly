\version "2.24.0"

% Richard Strauss (1864–1949)
% Also sprach Zarathustra, Op. 30 — Einleitung (Sonnenaufgang), cc. 1–21.
% Reducción analítica propia (Particell en 3 pentagramas) basada en la edición
% histórica de dominio público Joseph Aibl (Múnich, 1896, plancha 2859).
% Manifiesto .events.json 100 % auto-generado por musnim.ily.

\include "musnim.ily"

#(set-global-staff-size 16)

\header {
  tagline = ##f
}

\paper {
  paper-width = 297\mm
  paper-height = 340\mm
  indent = 0\mm
  short-indent = 0\mm
  top-margin = 5\mm
  bottom-margin = 5\mm
  left-margin = 5\mm
  right-margin = 5\mm
  system-system-spacing.basic-distance = #16
  system-system-spacing.padding = #4
  ragged-last = ##f
  ragged-bottom = ##t
  oddHeaderMarkup = ##f
  evenHeaderMarkup = ##f
  oddFooterMarkup = ##f
  evenFooterMarkup = ##f
}

global = {
  \key c \major
  \time 4/4
}

% Pentagrama 1: Naturmotiv (Trompetas en Do) y línea superior del ascenso
trumpetsMusic = {
  \global
  \tempo "Sehr breit"
  % Sistema 1: cc. 1–4 (Pedal grave de Do)
  r1 | r1 | r1 | r1 | \break

  % Sistema 2: cc. 5–8 (Exposición 1: Naturmotiv + Do M -> Do m)
  c'2\p g'2 |
  c''1\< |
  e''16\ff ees''8.~ ees''2. |
  r1 | \break

  % Sistema 3: cc. 9–12 (Exposición 2: Naturmotiv + Do m -> Do M)
  c'2\mf g'2 |
  c''1\< |
  ees''16\ff e''8.~ e''2. |
  r1 | \break

  % Sistema 4: cc. 13–16 (Exposición 3 + Giro a La menor en c. 15 + inicio del ascenso)
  c'2\f g'2 |
  c''1\< |
  e''16\ff a''8.~ a''2. |
  f''2\ff g''2 | \break

  % Sistema 5: cc. 17–21 (Ascenso cadencial molto cresc. + Tutti Do M en c. 21)
  a''2 g''4 f''4 |
  e''2\< f''4 g''4 |
  a''2 b''2 |
  g''4 a''4 b''2 |
  c'''2\fff r2 |
  \bar "|."
}

% Pentagrama 2: Masa armónica (Maderas / Bronces / Cuerdas)
harmonyMusic = {
  \global
  % Sistema 1: cc. 1–4
  r1 | r1 | r1 | r1 | \break

  % Sistema 2: cc. 5–8 (Do M -> Do m en c. 7)
  r1 |
  r1 |
  <c' e' g' c''>16\ff <c' ees' g' c''>8.~ <c' ees' g' c''>2. |
  r1 | \break

  % Sistema 3: cc. 9–12 (Do m -> Do M en c. 11)
  r1 |
  r1 |
  <c' ees' g' c''>16\ff <c' e' g' c''>8.~ <c' e' g' c''>2. |
  r1 | \break

  % Sistema 4: cc. 13–16 (La menor en c. 15; IV -> I6 en c. 16)
  r1 |
  r1 |
  <c' e' a' c''>16\ff <c' e' a' c''>8.~ <c' e' a' c''>2. |
  <f' a' c''>2\ff <e' g' c''>2 | \break

  % Sistema 5: cc. 17–21 (ii7 -> V -> I6 -> IV -> I6/4 -> V7 -> Tutti Do M)
  <d' f' a' c''>2 <d' g' b'>2 |
  <e' g' c''>2\< <f' a' c''>2 |
  <e' g' c''>2 <f' g' b' d''>2 |
  <e' g' c''>2 <g' b' d'' f''>2 |
  <c' e' g' c''>2\fff r2 |
  \bar "|."
}

% Pentagrama 3 (Voz superior): Timbales (ataques reales Do–Sol)
timpaniMusic = {
  \global
  % Sistema 1: cc. 1–4
  r1 | r1 | r1 | r1 | \break

  % Sistema 2: cc. 5–8
  r1 | r1 | r1 |
  c8^\ff^"Timp." g, c g, c g, c g, | \break

  % Sistema 3: cc. 9–12
  r1 | r1 | r1 |
  c8^\ff g, c g, c g, c g, | \break

  % Sistema 4: cc. 13–16
  r1 | r1 | r1 | r1 | \break

  % Sistema 5: cc. 17–21
  r1 |
  r2 g,4^\< c4 |
  g,8 c g, c g,8 c g, c |
  g,8 c g, c g,4 g,4 |
  c2^\fff r2 |
  \bar "|."
}

% Pentagrama 3 (Voz inferior): Pedal grave de Órgano / Contrabajos / Contrafagot
pedalMusic = {
  \global
  % Sistema 1: cc. 1–4 (Pedal continuo pp -> cresc.)
  c,1\pp_"Órg. / Cb."~ |
  c,1~ |
  c,1\<~ |
  c,1~ | \break

  % Sistema 2: cc. 5–8
  c,1~ |
  c,1~ |
  <c, c>1\ff~ |
  c,1\p~ | \break

  % Sistema 3: cc. 9–12
  c,1~ |
  c,1~ |
  <c, c>1\ff~ |
  c,1\p~ | \break

  % Sistema 4: cc. 13–16 (ruptura del pedal hacia La en c. 15)
  c,1~ |
  c,1 |
  a,1\ff |
  f,2 e,2 | \break

  % Sistema 5: cc. 17–21 (bajo cadencial -> órgano solo tras corte en c. 21)
  d,2 g,2 |
  e,2\< f,2 |
  g,1~ |
  g,1 |
  <c, c>1\fff_"Órg. solo" |
  \bar "|."
}

\score {
  \new StaffGroup <<
    \new Staff = "trumpets" {
      \clef treble
      \new Voice = "motif" \trumpetsMusic
    }
    \new Staff = "harmony" {
      \clef treble
      \new Voice = "chords" \harmonyMusic
    }
    \new Staff = "foundation" {
      \clef bass
      <<
        \new Voice = "timpani" { \voiceOne \timpaniMusic }
        \new Voice = "pedal" { \voiceTwo \pedalMusic }
      >>
    }
  >>
  \layout {
    \musnimBarNumbers
    \context {
      \StaffGroup
      \override StaffGrouper.staff-staff-spacing.basic-distance = #10
    }
  }
}
