% Musnim LilyPond 2.26 semantic SVG tagging helpers.
%
% Assigns unique SVG ids and data-musnim-* attributes across chords,
% multiple voices, multiple staves, and multi-system line breaks.
% Usage inside a .ly file:
%   \include "musnim.ily"
%   \new PianoStaff \with { \musnimGroup } <<
%     \new Staff = "rh" \with { \musnimStaff #"rh" } {
%       \new Voice = "soprano" \with { \musnimVoice #"rh" #"soprano" } {
%         <\musnimNote #"s-1" #"rh" #"soprano" a''
%          \musnimNote #"s-2" #"rh" #"soprano" c'''>2
%       }
%     }
%   >>
%   \layout { \musnimLayout }

#(define musnim--counter 0)
#(define musnim--systems '())

#(define (musnim--next-id prefix)
   (set! musnim--counter (+ musnim--counter 1))
   (string-append prefix "-" (number->string musnim--counter)))

#(define (musnim--system-index grob)
   (let ((sys (ly:grob-system grob)))
     (if (ly:grob? sys)
         (let ((found (assq sys musnim--systems)))
           (if found
               (cdr found)
               (let ((idx (+ (length musnim--systems) 1)))
                 (set! musnim--systems (cons (cons sys idx) musnim--systems))
                 idx)))
         #f)))

#(define (musnim--role-attrs role staff voice)
   (lambda (grob)
     (let* ((sys-idx (musnim--system-index grob))
            (base (if staff (string-append role "-" staff) role))
            (gid (musnim--next-id base))
            (attrs `((id . ,gid) (data-musnim-role . ,role))))
       (if staff
           (set! attrs (append attrs `((data-musnim-staff . ,staff)))))
       (if voice
           (set! attrs (append attrs `((data-musnim-voice . ,voice)))))
       (if sys-idx
           (set! attrs (append attrs `((data-musnim-system . ,(number->string sys-idx))))))
       attrs)))

#(define (musnim--head-id grob)
   (let ((oa (ly:grob-property grob 'output-attributes)))
     (and (list? oa) (assoc-ref oa 'data-musnim-id))))

#(define (musnim--stem-owners stem)
   (if (ly:grob? stem)
       (let* ((heads (ly:grob-object stem 'note-heads))
              (head-list (if (ly:grob-array? heads) (ly:grob-array->list heads) '())))
         (filter string? (map musnim--head-id head-list)))
       '()))

#(define (musnim--stem-attrs staff voice)
   (lambda (grob)
     (let* ((sys-idx (musnim--system-index grob))
            (owners (musnim--stem-owners grob))
            (gid (musnim--next-id "stem"))
            (attrs `((id . ,gid) (data-musnim-role . "stem"))))
       (if (pair? owners)
           (set! attrs (append attrs `((data-musnim-owner . ,(string-join owners ","))))))
       (if staff
           (set! attrs (append attrs `((data-musnim-staff . ,staff)))))
       (if voice
           (set! attrs (append attrs `((data-musnim-voice . ,voice)))))
       (if sys-idx
           (set! attrs (append attrs `((data-musnim-system . ,(number->string sys-idx))))))
       attrs)))

#(define (musnim--flag-attrs staff voice)
   (lambda (grob)
     (let* ((sys-idx (musnim--system-index grob))
            (stem (ly:grob-parent grob X))
            (owners (musnim--stem-owners stem))
            (gid (musnim--next-id "flag"))
            (attrs `((id . ,gid) (data-musnim-role . "flag"))))
       (if (pair? owners)
           (set! attrs (append attrs `((data-musnim-owner . ,(string-join owners ","))))))
       (if staff
           (set! attrs (append attrs `((data-musnim-staff . ,staff)))))
       (if voice
           (set! attrs (append attrs `((data-musnim-voice . ,voice)))))
       (if sys-idx
           (set! attrs (append attrs `((data-musnim-system . ,(number->string sys-idx))))))
       attrs)))

#(define (musnim--accidental-attrs staff voice)
   (lambda (grob)
     (let* ((sys-idx (musnim--system-index grob))
            (parent (ly:grob-parent grob Y))
            (owner (if (ly:grob? parent) (musnim--head-id parent) #f))
            (gid (musnim--next-id "accidental"))
            (attrs `((id . ,gid) (data-musnim-role . "accidental"))))
       (if owner
           (set! attrs (append attrs `((data-musnim-owner . ,owner)))))
       (if staff
           (set! attrs (append attrs `((data-musnim-staff . ,staff)))))
       (if voice
           (set! attrs (append attrs `((data-musnim-voice . ,voice)))))
       (if sys-idx
           (set! attrs (append attrs `((data-musnim-system . ,(number->string sys-idx))))))
       attrs)))

musnimNote =
#(define-music-function (note-id staff voice music) (string? string? string? ly:music?)
   #{
     \tweak NoteHead.output-attributes
       #(lambda (grob)
          (let* ((sys-idx (musnim--system-index grob))
                 (attrs `((id . ,(string-append "note-" note-id))
                          (data-musnim-id . ,note-id)
                          (data-musnim-staff . ,staff)
                          (data-musnim-voice . ,voice))))
            (if sys-idx
                (append attrs `((data-musnim-system . ,(number->string sys-idx))))
                attrs)))
     #music
   #})

musnimStaff =
#(define-scheme-function (staff) (string?)
   #{
     \with {
       \override StaffSymbol.output-attributes = #(musnim--role-attrs "staff" staff #f)
       \override Clef.output-attributes = #(musnim--role-attrs "clef" staff #f)
       \override TimeSignature.output-attributes = #(musnim--role-attrs "meter" staff #f)
       \override KeySignature.output-attributes = #(musnim--role-attrs "key" staff #f)
       \override BarLine.output-attributes = #(musnim--role-attrs "barline" staff #f)
       \override LedgerLineSpanner.output-attributes = #(musnim--role-attrs "ledger" staff #f)
     }
   #})

musnimVoice =
#(define-scheme-function (staff voice) (string? string?)
   #{
     \with {
       \override Stem.output-attributes = #(musnim--stem-attrs staff voice)
       \override Flag.output-attributes = #(musnim--flag-attrs staff voice)
       \override Accidental.output-attributes = #(musnim--accidental-attrs staff voice)
     }
   #})

musnimGroup =
\with {
  \override SystemStartBrace.output-attributes = #(musnim--role-attrs "brace" #f #f)
  \override SystemStartBracket.output-attributes = #(musnim--role-attrs "bracket" #f #f)
  \override SpanBar.output-attributes = #(musnim--role-attrs "span-bar" #f #f)
}

musnimLayout =
\layout {
  \context {
    \Score
    \remove Bar_number_engraver
    \override SystemStartBar.output-attributes = #(musnim--role-attrs "system-bar" #f #f)
  }
}
