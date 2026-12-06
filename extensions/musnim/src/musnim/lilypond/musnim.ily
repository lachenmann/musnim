% Musnim LilyPond 2.26 semantic SVG tagging and automatic event extraction.
%
% Features:
%   - Automatic 1:1 data-musnim-id tagging on NoteHeads (preserving any
%     explicit \musnimNote or \musnimAlias analytical identifier).
%   - Automatic export of <output-base>.events.json synchronized with the SVG,
%     recording exact rational onset/duration, pitch, measure, staff, voice,
%     chord_id, tie_from / is_tied_continuation, and rests.
%   - Layer A pure-vector SVG tagging (0 <text> nodes): StaffSymbol, Clef,
%     TimeSignature, KeySignature, BarLine, LedgerLineSpanner, Rest,
%     MultiMeasureRest, SystemStartBrace, SystemStartBracket, SystemStartBar,
%     SpanBar, NoteHead, Stem, Flag, Beam, Accidental, Dots, Tie, Slur,
%     Script (articulations), and Hairpin.
%
% Minimal usage:
%   \include "musnim.ily"
%   \score {
%     \new PianoStaff <<
%       \new Staff = "rh" { \clef treble c'4 d' e' f' }
%       \new Staff = "lh" { \clef bass c2 g2 }
%     >>
%     \musnimLayout
%   }

#(use-modules (srfi srfi-1))

#(define musnim--counter 0)
#(define musnim--note-counter 0)
#(define musnim--rest-counter 0)
#(define musnim--systems '())
#(define musnim--staff-names '())
#(define musnim--voice-names '())
#(define musnim--note-records '())
#(define musnim--rest-records '())
#(define musnim--note-meta '())
#(define musnim--rest-meta '())
#(define musnim--ties '())
#(define musnim--hairpin-meta '())
#(define musnim--dynamic-records '())
#(define musnim--mark-records '())

#(define (musnim--reset-state!)
   (set! musnim--counter 0)
   (set! musnim--note-counter 0)
   (set! musnim--rest-counter 0)
   (set! musnim--systems '())
   (set! musnim--staff-names '())
   (set! musnim--voice-names '())
   (set! musnim--note-records '())
   (set! musnim--rest-records '())
   (set! musnim--note-meta '())
   (set! musnim--rest-meta '())
   (set! musnim--ties '())
   (set! musnim--hairpin-meta '())
   (set! musnim--dynamic-records '())
   (set! musnim--mark-records '()))

#(define (musnim--next-id prefix)
   (set! musnim--counter (+ musnim--counter 1))
   (string-append prefix "-" (number->string musnim--counter)))

#(define (musnim--next-note-id)
   (set! musnim--note-counter (+ musnim--note-counter 1))
   (string-append "n-" (number->string musnim--note-counter)))

#(define (musnim--next-rest-id prefix)
   (set! musnim--rest-counter (+ musnim--rest-counter 1))
   (string-append prefix "-" (number->string musnim--rest-counter)))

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

#(define (musnim--resolve-staff-name context)
   (let ((staff-ctx (if (eq? (ly:context-name context) 'Staff)
                        context
                        (ly:context-find context 'Staff))))
     (if (ly:context? staff-ctx)
         (let ((cid (ly:context-id staff-ctx)))
           (if (and (string? cid) (not (string-null? cid)))
               cid
               (let ((found (assq staff-ctx musnim--staff-names)))
                 (if found
                     (cdr found)
                     (let ((name (string-append "staff-" (number->string (+ (length musnim--staff-names) 1)))))
                       (set! musnim--staff-names (cons (cons staff-ctx name) musnim--staff-names))
                       name)))))
         #f)))

#(define (musnim--resolve-voice-name context)
   (let ((voice-ctx (if (eq? (ly:context-name context) 'Voice)
                        context
                        (ly:context-find context 'Voice))))
     (if (ly:context? voice-ctx)
         (let ((cid (ly:context-id voice-ctx)))
           (if (and (string? cid) (not (string-null? cid)))
               cid
               (let ((found (assq voice-ctx musnim--voice-names)))
                 (if found
                     (cdr found)
                     (let* ((staff (musnim--resolve-staff-name voice-ctx))
                            (idx (+ (length musnim--voice-names) 1))
                            (name (if staff
                                      (string-append staff "-v" (number->string idx))
                                      (string-append "voice-" (number->string idx)))))
                       (set! musnim--voice-names (cons (cons voice-ctx name) musnim--voice-names))
                       name)))))
         #f)))

#(define (musnim--unique-strings lst)
   (let loop ((items lst) (acc '()))
     (if (null? items)
         (reverse acc)
         (let ((x (car items)))
           (if (and (string? x) (not (string-null? x)) (not (member x acc)))
               (loop (cdr items) (cons x acc))
               (loop (cdr items) acc))))))

#(define (musnim--pitch->string pitch)
   (if (ly:pitch? pitch)
       (let* ((names #("C" "D" "E" "F" "G" "A" "B"))
              (letter (vector-ref names (ly:pitch-notename pitch)))
              (alt (ly:pitch-alteration pitch))
              (acc (cond
                     ((= alt 0) "")
                     ((= alt 1/2) "#")
                     ((= alt -1/2) "b")
                     ((= alt 1) "##")
                     ((= alt -1) "bb")
                     (else "")))
              (oct (+ (ly:pitch-octave pitch) 4)))
         (string-append letter acc (number->string oct)))
       #f))

#(define (musnim--head-id grob)
   (if (ly:grob? grob)
       (let ((meta (assq grob musnim--note-meta)))
         (if meta
             (assoc-ref (cdr meta) 'id)
             (let ((oa (ly:grob-property grob 'output-attributes)))
               (and (list? oa) (assoc-ref oa 'data-musnim-id)))))
       #f))

#(define (musnim--rest-id grob)
   (if (ly:grob? grob)
       (let ((meta (assq grob musnim--rest-meta)))
         (if meta
             (assoc-ref (cdr meta) 'id)
             (let ((oa (ly:grob-property grob 'output-attributes)))
               (and (list? oa) (assoc-ref oa 'data-musnim-rest-id)))))
       #f))

#(define (musnim--note-column-ids nc)
   (if (ly:grob? nc)
       (let* ((heads (ly:grob-object nc 'note-heads))
              (head-list (if (ly:grob-array? heads) (ly:grob-array->list heads) '())))
         (musnim--unique-strings (map musnim--head-id head-list)))
       '()))

#(define (musnim--stem-owners stem)
   (if (ly:grob? stem)
       (let* ((heads (ly:grob-object stem 'note-heads))
              (head-list (if (ly:grob-array? heads) (ly:grob-array->list heads) '())))
         (musnim--unique-strings (map musnim--head-id head-list)))
       '()))

#(define (musnim--extract-text val)
   (cond
     ((string? val)
      (let ((trimmed (string-trim-both val)))
        (if (string-null? trimmed) #f trimmed)))
     ((markup? val)
      (let* ((s (markup->string val))
             (trimmed (if (string? s) (string-trim-both s) "")))
        (if (string-null? trimmed) #f trimmed)))
     (else #f)))

#(define (musnim--build-attrs-ext role gid staff voice sys-idx owners subtype rest-id text measure)
   (let ((attrs `((id . ,gid) (data-musnim-role . ,role))))
     (if (and (pair? owners) (not (null? owners)))
         (set! attrs (append attrs `((data-musnim-owner . ,(string-join owners ","))))))
     (if staff
         (set! attrs (append attrs `((data-musnim-staff . ,staff)))))
     (if voice
         (set! attrs (append attrs `((data-musnim-voice . ,voice)))))
     (if sys-idx
         (set! attrs (append attrs `((data-musnim-system . ,(number->string sys-idx))))))
     (if subtype
         (set! attrs (append attrs `((data-musnim-subtype . ,subtype)))))
     (if rest-id
         (set! attrs (append attrs `((data-musnim-rest-id . ,rest-id)))))
     (if (and (string? text) (not (string-null? text)))
         (set! attrs (append attrs `((data-musnim-text . ,text)))))
     (if (and (number? measure) (>= measure 1))
         (set! attrs (append attrs `((data-musnim-measure . ,(number->string measure))))))
     attrs))

#(define (musnim--build-attrs role gid staff voice sys-idx owners subtype rest-id)
   (musnim--build-attrs-ext role gid staff voice sys-idx owners subtype rest-id #f #f))

#(define (musnim--role-attrs role staff voice)
   (lambda (grob)
     (let* ((sys-idx (musnim--system-index grob))
            (base (if staff (string-append role "-" staff) role))
            (gid (musnim--next-id base)))
       (musnim--build-attrs role gid staff voice sys-idx '() #f #f))))

#(define (musnim--note-attrs note-id staff voice)
   (lambda (grob)
     (let* ((sys-idx (musnim--system-index grob))
            (attrs `((id . ,(string-append "note-" note-id))
                     (data-musnim-id . ,note-id))))
       (if staff
           (set! attrs (append attrs `((data-musnim-staff . ,staff)))))
       (if voice
           (set! attrs (append attrs `((data-musnim-voice . ,voice)))))
       (if sys-idx
           (set! attrs (append attrs `((data-musnim-system . ,(number->string sys-idx))))))
       attrs)))

#(define (musnim--rest-attrs role rest-id staff voice)
   (lambda (grob)
     (let* ((sys-idx (musnim--system-index grob))
            (gid (string-append role "-" rest-id)))
       (musnim--build-attrs role gid staff voice sys-idx '() #f rest-id))))

#(define (musnim--stem-attrs staff voice)
   (lambda (grob)
     (let* ((sys-idx (musnim--system-index grob))
            (owners (musnim--stem-owners grob))
            (gid (musnim--next-id "stem")))
       (musnim--build-attrs "stem" gid staff voice sys-idx owners #f #f))))

#(define (musnim--flag-attrs staff voice)
   (lambda (grob)
     (let* ((sys-idx (musnim--system-index grob))
            (stem (ly:grob-parent grob X))
            (owners (musnim--stem-owners stem))
            (gid (musnim--next-id "flag")))
       (musnim--build-attrs "flag" gid staff voice sys-idx owners #f #f))))

#(define (musnim--beam-attrs staff voice)
   (lambda (grob)
     (let* ((sys-idx (musnim--system-index grob))
            (stems (ly:grob-object grob 'stems))
            (stem-list (if (ly:grob-array? stems) (ly:grob-array->list stems) '()))
            (owners (musnim--unique-strings
                      (apply append (map musnim--stem-owners stem-list))))
            (gid (musnim--next-id "beam")))
       (musnim--build-attrs "beam" gid staff voice sys-idx owners #f #f))))

#(define (musnim--accidental-attrs staff voice)
   (lambda (grob)
     (let* ((sys-idx (musnim--system-index grob))
            (parent (ly:grob-parent grob Y))
            (owner (if (ly:grob? parent) (musnim--head-id parent) #f))
            (owners (if owner (list owner) '()))
            (gid (musnim--next-id "accidental")))
       (musnim--build-attrs "accidental" gid staff voice sys-idx owners #f #f))))

#(define (musnim--dots-attrs staff voice)
   (lambda (grob)
     (let* ((sys-idx (musnim--system-index grob))
            (parent (ly:grob-parent grob Y))
            (note-owner (if (ly:grob? parent) (musnim--head-id parent) #f))
            (rest-owner (if (and (not note-owner) (ly:grob? parent))
                            (musnim--rest-id parent)
                            #f))
            (owners (cond
                      (note-owner (list note-owner))
                      (rest-owner (list rest-owner))
                      (else '())))
            (gid (musnim--next-id "dots")))
       (musnim--build-attrs "dots" gid staff voice sys-idx owners #f #f))))

#(define (musnim--tie-attrs staff voice)
   (lambda (grob)
     (let* ((sys-idx (musnim--system-index grob))
            (orig (ly:grob-original grob))
            (ref (if (ly:grob? orig) orig grob))
            (left-h (ly:spanner-bound ref LEFT))
            (right-h (ly:spanner-bound ref RIGHT))
            (owners (musnim--unique-strings
                      (list (musnim--head-id left-h)
                            (musnim--head-id right-h))))
            (gid (musnim--next-id "tie")))
       (musnim--build-attrs "tie" gid staff voice sys-idx owners #f #f))))

#(define (musnim--slur-attrs staff voice)
   (lambda (grob)
     (let* ((sys-idx (musnim--system-index grob))
            (orig (ly:grob-original grob))
            (ref (if (ly:grob? orig) orig grob))
            (ncs (ly:grob-object ref 'note-columns))
            (nc-list (if (ly:grob-array? ncs) (ly:grob-array->list ncs) '()))
            (bound-l (ly:spanner-bound ref LEFT))
            (bound-r (ly:spanner-bound ref RIGHT))
            (all-ncs (append nc-list
                             (if (ly:grob? bound-l) (list bound-l) '())
                             (if (ly:grob? bound-r) (list bound-r) '())))
            (owners (musnim--unique-strings
                      (apply append (map musnim--note-column-ids all-ncs))))
            (gid (musnim--next-id "slur")))
       (musnim--build-attrs "slur" gid staff voice sys-idx owners #f #f))))

#(define (musnim--script-attrs staff voice)
   (lambda (grob)
     (let* ((sys-idx (musnim--system-index grob))
            (px (ly:grob-parent grob X))
            (owners
              (cond
                ((and (ly:grob? px) (eq? (grob::name px) 'NoteColumn))
                 (musnim--note-column-ids px))
                ((and (ly:grob? px) (eq? (grob::name px) 'NoteHead))
                 (let ((nc (ly:grob-parent px X)))
                   (if (and (ly:grob? nc) (eq? (grob::name nc) 'NoteColumn))
                       (let ((ids (musnim--note-column-ids nc)))
                         (if (pair? ids) ids (musnim--unique-strings (list (musnim--head-id px)))))
                       (musnim--unique-strings (list (musnim--head-id px))))))
                (else '())))
            (ev (event-cause grob))
            (art (and ev (ly:event-property ev 'articulation-type)))
            (subtype (cond
                       ((string? art) art)
                       ((symbol? art) (symbol->string art))
                       (else #f)))
            (gid (musnim--next-id "articulation")))
       (musnim--build-attrs "articulation" gid staff voice sys-idx owners subtype #f))))

#(define (musnim--hairpin-attrs staff voice)
   (lambda (grob)
     (let* ((sys-idx (musnim--system-index grob))
            (orig (ly:grob-original grob))
            (ref (if (ly:grob? orig) orig grob))
            (bl (ly:spanner-bound ref LEFT))
            (br (ly:spanner-bound ref RIGHT))
            (bl-ids (if (and (ly:grob? bl) (eq? (grob::name bl) 'NoteColumn))
                        (musnim--note-column-ids bl)
                        '()))
            (br-ids (if (and (ly:grob? br) (eq? (grob::name br) 'NoteColumn))
                        (musnim--note-column-ids br)
                        '()))
            (start-mom (and (ly:grob? bl) (let ((w (grob::when bl))) (and (ly:moment? w) (ly:moment-main w)))))
            (end-mom (and (ly:grob? br) (let ((w (grob::when br))) (and (ly:moment? w) (ly:moment-main w)))))
            (span-ids
              (if (and (number? start-mom) (number? end-mom))
                  (let* ((br-is-nc (and (ly:grob? br) (eq? (grob::name br) 'NoteColumn)))
                         (matching
                           (filter
                             (lambda (rec)
                               (let ((r-staff (assoc-ref rec 'staff))
                                     (r-voice (assoc-ref rec 'voice))
                                     (r-onset (assoc-ref rec 'onset)))
                                 (and (equal? r-staff staff)
                                      (equal? r-voice voice)
                                      (>= r-onset start-mom)
                                      (if br-is-nc (<= r-onset end-mom) (< r-onset end-mom)))))
                             musnim--note-records))
                         (ordered
                           (sort matching
                             (lambda (a b)
                               (let ((oa (assoc-ref a 'onset))
                                     (ob (assoc-ref b 'onset)))
                                 (if (not (= oa ob))
                                     (< oa ob)
                                     (< (assoc-ref a 'seq) (assoc-ref b 'seq))))))))
                    (map (lambda (rec) (assoc-ref rec 'id)) ordered))
                  '()))
            (owners (musnim--unique-strings (append bl-ids span-ids br-ids)))
            (grow (ly:grob-property ref 'grow-direction))
            (subtype (cond
                       ((equal? grow RIGHT) "crescendo")
                       ((equal? grow LEFT) "decrescendo")
                       (else #f)))
            (gid (musnim--next-id "hairpin")))
       (musnim--build-attrs "hairpin" gid staff voice sys-idx owners subtype #f))))

#(define (musnim--tuplet-owners bracket)
   (if (ly:grob? bracket)
       (let* ((ncs (ly:grob-object bracket 'note-columns))
              (nc-list (if (ly:grob-array? ncs) (ly:grob-array->list ncs) '())))
         (musnim--unique-strings
           (apply append (map musnim--note-column-ids nc-list))))
       '()))

#(define (musnim--dynamic-attrs staff voice measure)
   (lambda (grob)
     (let* ((sys-idx (musnim--system-index grob))
            (px (ly:grob-parent grob X))
            (owners (if (and (ly:grob? px) (eq? (grob::name px) 'NoteColumn))
                        (musnim--note-column-ids px)
                        '()))
            (txt (musnim--extract-text (ly:grob-property grob 'text)))
            (gid (musnim--next-id "dynamic")))
       (musnim--build-attrs-ext "dynamic" gid staff voice sys-idx owners txt #f txt measure))))

#(define (musnim--tuplet-bracket-attrs staff voice measure)
   (lambda (grob)
     (let* ((sys-idx (musnim--system-index grob))
            (orig (ly:grob-original grob))
            (ref (if (ly:grob? orig) orig grob))
            (owners (musnim--tuplet-owners ref))
            (gid (musnim--next-id "tuplet-bracket")))
       (musnim--build-attrs-ext "tuplet-bracket" gid staff voice sys-idx owners #f #f #f measure))))

#(define (musnim--tuplet-number-attrs staff voice measure)
   (lambda (grob)
     (let* ((sys-idx (musnim--system-index grob))
            (bracket (ly:grob-object grob 'bracket))
            (orig-brk (and (ly:grob? bracket) (ly:grob-original bracket)))
            (ref-brk (if (ly:grob? orig-brk) orig-brk bracket))
            (owners (musnim--tuplet-owners ref-brk))
            (txt (musnim--extract-text (ly:grob-property grob 'text)))
            (gid (musnim--next-id "tuplet-number")))
       (musnim--build-attrs-ext "tuplet-number" gid staff voice sys-idx owners txt #f txt measure))))

#(define (musnim--bar-number-attrs measure)
   (lambda (grob)
     (let* ((sys-idx (musnim--system-index grob))
            (txt (musnim--extract-text (ly:grob-property grob 'text)))
            (eff-measure (if (and (string? txt) (string->number txt))
                             (string->number txt)
                             measure))
            (gid (musnim--next-id "bar-number")))
       (musnim--build-attrs-ext "bar-number" gid #f #f sys-idx '() #f #f txt eff-measure))))

#(define (musnim--tempo-attrs measure)
   (lambda (grob)
     (let* ((sys-idx (musnim--system-index grob))
            (ev (event-cause grob))
            (ev-txt (and ev (musnim--extract-text (ly:event-property ev 'text))))
            (grob-txt (musnim--extract-text (ly:grob-property grob 'text)))
            (txt (or ev-txt grob-txt))
            (gid (musnim--next-id "tempo")))
       (musnim--build-attrs-ext "tempo" gid #f #f sys-idx '() #f #f txt measure))))

#(define (musnim--text-script-attrs staff voice measure)
   (lambda (grob)
     (let* ((sys-idx (musnim--system-index grob))
            (px (ly:grob-parent grob X))
            (owners (if (and (ly:grob? px) (eq? (grob::name px) 'NoteColumn))
                        (musnim--note-column-ids px)
                        '()))
            (txt (musnim--extract-text (ly:grob-property grob 'text)))
            (gid (musnim--next-id "text-script")))
       (musnim--build-attrs-ext "text-script" gid staff voice sys-idx owners #f #f txt measure))))

#(define (musnim--lyric-attrs measure)
   (lambda (grob)
     (let* ((sys-idx (musnim--system-index grob))
            (px (ly:grob-parent grob X))
            (owners (if (and (ly:grob? px) (eq? (grob::name px) 'NoteColumn))
                        (musnim--note-column-ids px)
                        '()))
            (txt (musnim--extract-text (ly:grob-property grob 'text)))
            (gid (musnim--next-id "lyric")))
       (musnim--build-attrs-ext "lyric" gid #f #f sys-idx owners #f #f txt measure))))

#(define (musnim--lyric-hyphen-attrs measure)
   (lambda (grob)
     (let* ((sys-idx (musnim--system-index grob))
            (orig (ly:grob-original grob))
            (ref (if (ly:grob? orig) orig grob))
            (bl (ly:spanner-bound ref LEFT))
            (br (ly:spanner-bound ref RIGHT))
            (owners-of (lambda (syl)
                         (if (and (ly:grob? syl) (eq? (grob::name syl) 'LyricText))
                             (let ((nc (ly:grob-parent syl X)))
                               (if (and (ly:grob? nc) (eq? (grob::name nc) 'NoteColumn))
                                   (musnim--note-column-ids nc)
                                   '()))
                             '())))
            (owners (musnim--unique-strings (append (owners-of bl) (owners-of br))))
            (gid (musnim--next-id "lyric-hyphen")))
       (musnim--build-attrs-ext "lyric-hyphen" gid #f #f sys-idx owners #f #f #f measure))))

% --- JSON serializer (pure Guile, zero external dependencies) ---

#(define (musnim--json-escape str)
   (let loop ((chars (string->list str)) (acc '()))
     (if (null? chars)
         (list->string (reverse acc))
         (let ((c (car chars)))
           (cond
             ((char=? c #\\) (loop (cdr chars) (cons #\\ (cons #\\ acc))))
             ((char=? c #\") (loop (cdr chars) (cons #\" (cons #\\ acc))))
             ((char=? c #\newline) (loop (cdr chars) (cons #\n (cons #\\ acc))))
             (else (loop (cdr chars) (cons c acc))))))))

#(define (musnim--json-str val)
   (if (string? val)
       (string-append "\"" (musnim--json-escape val) "\"")
       "null"))

#(define (musnim--json-rational r)
   (let ((num (numerator r))
         (den (denominator r)))
     (string-append "\"" (number->string num) "/" (number->string den) "\"")))

#(define (musnim--json-float r)
   (let* ((f (exact->inexact r))
          (s (number->string f)))
     (if (and (not (string-index s #\.)) (not (string-index s #\e)))
         (string-append s ".0")
         s)))

#(define (musnim--write-events-json!)
   (let* ((base (ly:parser-output-name))
          (path (string-append base ".events.json"))
          ;; Resolve ties from Tie grobs collected during translation.
          (tie-map
            (filter-map
              (lambda (t)
                (let* ((lh (ly:spanner-bound t LEFT))
                       (rh (ly:spanner-bound t RIGHT))
                       (lid (musnim--head-id lh))
                       (rid (musnim--head-id rh)))
                  (and (string? lid) (string? rid) (cons rid lid))))
              musnim--ties))
          ;; Sort notes chronologically by onset, then staff, voice, seq.
          (sorted-notes
            (sort (reverse musnim--note-records)
                  (lambda (a b)
                    (let ((oa (assoc-ref a 'onset))
                          (ob (assoc-ref b 'onset)))
                      (if (not (= oa ob))
                          (< oa ob)
                          (< (assoc-ref a 'seq) (assoc-ref b 'seq)))))))
          ;; Detect chords: >1 note in the same (staff, voice, onset).
          (chord-groups '())
          (chord-id-by-key '())
          (chord-counter 0))
     (for-each
       (lambda (rec)
         (let* ((key (list (assoc-ref rec 'staff)
                           (assoc-ref rec 'voice)
                           (assoc-ref rec 'onset)))
                (entry (assoc key chord-groups)))
           (if entry
               (set-cdr! entry (+ (cdr entry) 1))
               (set! chord-groups (cons (cons key 1) chord-groups)))))
       sorted-notes)
     (for-each
       (lambda (rec)
         (let* ((key (list (assoc-ref rec 'staff)
                           (assoc-ref rec 'voice)
                           (assoc-ref rec 'onset)))
                (cnt (assoc-ref chord-groups key)))
           (if (and cnt (> cnt 1) (not (assoc key chord-id-by-key)))
               (begin
                 (set! chord-counter (+ chord-counter 1))
                 (set! chord-id-by-key
                       (cons (cons key (string-append "ch-" (number->string chord-counter)))
                             chord-id-by-key))))))
       sorted-notes)
     (let ((sorted-rests
             (sort (reverse musnim--rest-records)
                   (lambda (a b)
                     (let ((oa (assoc-ref a 'onset))
                           (ob (assoc-ref b 'onset)))
                       (if (not (= oa ob))
                           (< oa ob)
                           (< (assoc-ref a 'seq) (assoc-ref b 'seq))))))))
       (call-with-output-file path
         (lambda (port)
           (display "{\n" port)
           (display "  \"schema\": \"musnim.note-events.v0.3\",\n" port)
           (display "  \"generator\": \"musnim.ily\",\n" port)
           (display "  \"beat_unit\": \"quarter\",\n" port)
           (display "  \"events\": [\n" port)
           (let loop ((items sorted-notes))
             (when (pair? items)
               (let* ((rec (car items))
                      (nid (assoc-ref rec 'id))
                      (pitch (assoc-ref rec 'pitch))
                      (onset (assoc-ref rec 'onset))
                      (dur (assoc-ref rec 'duration))
                      (measure (assoc-ref rec 'measure))
                      (staff (assoc-ref rec 'staff))
                      (voice (assoc-ref rec 'voice))
                      (key (list staff voice onset))
                      (chord-id (assoc-ref chord-id-by-key key))
                      (tie-from (assoc-ref tie-map nid))
                      (is-tied (if (string? tie-from) "true" "false")))
                 (display "    {" port)
                 (display (string-append "\"id\": " (musnim--json-str nid)) port)
                 (display (string-append ", \"pitch\": " (musnim--json-str pitch)) port)
                 (display (string-append ", \"onset\": " (musnim--json-rational onset)) port)
                 (display (string-append ", \"duration\": " (musnim--json-rational dur)) port)
                 (display (string-append ", \"onset_beats\": " (musnim--json-float (* onset 4))) port)
                 (display (string-append ", \"duration_beats\": " (musnim--json-float (* dur 4))) port)
                 (display (string-append ", \"measure\": " (number->string measure)) port)
                 (display (string-append ", \"staff\": " (musnim--json-str staff)) port)
                 (display (string-append ", \"voice\": " (musnim--json-str voice)) port)
                 (display (string-append ", \"chord_id\": " (musnim--json-str chord-id)) port)
                 (display (string-append ", \"tie_from\": " (musnim--json-str tie-from)) port)
                 (display (string-append ", \"is_tied_continuation\": " is-tied) port)
                 (display (if (pair? (cdr items)) "},\n" "}\n") port))
               (loop (cdr items))))
           (display "  ],\n" port)
           (display "  \"rests\": [\n" port)
           (let loop ((items sorted-rests))
             (when (pair? items)
               (let* ((rec (car items))
                      (rid (assoc-ref rec 'id))
                      (kind (assoc-ref rec 'kind))
                      (onset (assoc-ref rec 'onset))
                      (dur (assoc-ref rec 'duration))
                      (measure (assoc-ref rec 'measure))
                      (staff (assoc-ref rec 'staff))
                      (voice (assoc-ref rec 'voice)))
                 (display "    {" port)
                 (display (string-append "\"id\": " (musnim--json-str rid)) port)
                 (display (string-append ", \"kind\": " (musnim--json-str kind)) port)
                 (display (string-append ", \"onset\": " (musnim--json-rational onset)) port)
                 (display (string-append ", \"duration\": " (musnim--json-rational dur)) port)
                 (display (string-append ", \"onset_beats\": " (musnim--json-float (* onset 4))) port)
                 (display (string-append ", \"duration_beats\": " (musnim--json-float (* dur 4))) port)
                 (display (string-append ", \"measure\": " (number->string measure)) port)
                 (display (string-append ", \"staff\": " (musnim--json-str staff)) port)
                 (display (string-append ", \"voice\": " (musnim--json-str voice)) port)
                 (display (if (pair? (cdr items)) "},\n" "}\n") port))
               (loop (cdr items))))
           (display "  ],\n" port)
           (display "  \"dynamics\": [\n" port)
           (let ((sorted-dyns
                   (sort (reverse musnim--dynamic-records)
                         (lambda (a b)
                           (let ((oa (assoc-ref a 'onset))
                                 (ob (assoc-ref b 'onset)))
                             (if (not (= oa ob))
                                 (< oa ob)
                                 (< (assoc-ref a 'seq) (assoc-ref b 'seq))))))))
             (let loop ((items sorted-dyns))
               (when (pair? items)
                 (let* ((rec (car items))
                        (txt (assoc-ref rec 'text))
                        (onset (assoc-ref rec 'onset))
                        (measure (assoc-ref rec 'measure))
                        (staff (assoc-ref rec 'staff))
                        (voice (assoc-ref rec 'voice))
                        (grob (assoc-ref rec 'grob))
                        (px (and (ly:grob? grob) (ly:grob-parent grob X)))
                        (owners (if (and (ly:grob? px) (eq? (grob::name px) 'NoteColumn))
                                    (musnim--note-column-ids px)
                                    '())))
                   (display "    {" port)
                   (display (string-append "\"text\": " (musnim--json-str txt)) port)
                   (display (string-append ", \"onset\": " (musnim--json-rational onset)) port)
                   (display (string-append ", \"onset_beats\": " (musnim--json-float (* onset 4))) port)
                   (display (string-append ", \"measure\": " (number->string measure)) port)
                   (display (string-append ", \"staff\": " (musnim--json-str staff)) port)
                   (display (string-append ", \"voice\": " (musnim--json-str voice)) port)
                   (display ", \"owners\": [" port)
                   (display (string-join (map musnim--json-str owners) ", ") port)
                   (display "]" port)
                   (display (if (pair? (cdr items)) "},\n" "}\n") port))
                 (loop (cdr items)))))
           (display "  ],\n" port)
           (display "  \"marks\": [\n" port)
           (let ((sorted-marks
                   (sort (reverse musnim--mark-records)
                         (lambda (a b)
                           (let ((oa (assoc-ref a 'onset))
                                 (ob (assoc-ref b 'onset)))
                             (if (not (= oa ob))
                                 (< oa ob)
                                 (< (assoc-ref a 'seq) (assoc-ref b 'seq))))))))
             (let loop ((items sorted-marks))
               (when (pair? items)
                 (let* ((rec (car items))
                        (kind (assoc-ref rec 'kind))
                        (txt (assoc-ref rec 'text))
                        (onset (assoc-ref rec 'onset))
                        (measure (assoc-ref rec 'measure))
                        (staff (assoc-ref rec 'staff))
                        (voice (assoc-ref rec 'voice)))
                   (display "    {" port)
                   (display (string-append "\"kind\": " (musnim--json-str kind)) port)
                   (display (string-append ", \"text\": " (musnim--json-str txt)) port)
                   (display (string-append ", \"onset\": " (musnim--json-rational onset)) port)
                   (display (string-append ", \"onset_beats\": " (musnim--json-float (* onset 4))) port)
                   (display (string-append ", \"measure\": " (number->string measure)) port)
                   (display (string-append ", \"staff\": " (musnim--json-str staff)) port)
                   (display (string-append ", \"voice\": " (musnim--json-str voice)) port)
                   (display (if (pair? (cdr items)) "},\n" "}\n") port))
                 (loop (cdr items)))))
           (display "  ]\n" port)
           (display "}\n" port))))))

% --- Automatic Score / Staff / Voice Engravers ---

#(define musnim-score-engraver
   (lambda (context)
     (musnim--reset-state!)
     (make-engraver
       (acknowledgers
         ((system-start-delimiter-interface engraver grob source)
          (let ((nm (grob::name grob)))
            (cond
              ((eq? nm 'SystemStartBrace)
               (ly:grob-set-property! grob 'output-attributes
                 (musnim--role-attrs "brace" #f #f)))
              ((eq? nm 'SystemStartBracket)
               (ly:grob-set-property! grob 'output-attributes
                 (musnim--role-attrs "bracket" #f #f)))
              ((eq? nm 'SystemStartBar)
               (ly:grob-set-property! grob 'output-attributes
                 (musnim--role-attrs "system-bar" #f #f))))))
         ((span-bar-interface engraver grob source)
          (ly:grob-set-property! grob 'output-attributes
            (musnim--role-attrs "span-bar" #f #f)))
         ((bar-number-interface engraver grob source)
          (let ((measure (ly:context-property context 'currentBarNumber)))
            (ly:grob-set-property! grob 'output-attributes
              (musnim--bar-number-attrs measure))))
         ((metronome-mark-interface engraver grob source)
          (let* ((measure (ly:context-property context 'currentBarNumber))
                 (mom (ly:context-current-moment context))
                 (onset (ly:moment-main mom))
                 (ev (event-cause grob))
                 (txt (or (and ev (musnim--extract-text (ly:event-property ev 'text)))
                          (musnim--extract-text (ly:grob-property grob 'text))))
                 (seq (+ (length musnim--mark-records) 1)))
            (set! musnim--mark-records
                  (cons `((seq . ,seq)
                          (kind . "tempo")
                          (text . ,txt)
                          (onset . ,onset)
                          (measure . ,measure)
                          (staff . #f)
                          (voice . #f))
                        musnim--mark-records))
            (ly:grob-set-property! grob 'output-attributes
              (musnim--tempo-attrs measure)))))
       ((finalize translator)
        (if (or (pair? musnim--note-records) (pair? musnim--rest-records))
            (musnim--write-events-json!))))))

#(define musnim-staff-engraver
   (lambda (context)
     (let ((staff (musnim--resolve-staff-name context)))
       (make-engraver
         (acknowledgers
           ((staff-symbol-interface engraver grob source)
            (ly:grob-set-property! grob 'output-attributes
              (musnim--role-attrs "staff" staff #f)))
           ((clef-interface engraver grob source)
            (ly:grob-set-property! grob 'output-attributes
              (musnim--role-attrs "clef" staff #f)))
           ((time-signature-interface engraver grob source)
            (ly:grob-set-property! grob 'output-attributes
              (musnim--role-attrs "meter" staff #f)))
           ((key-signature-interface engraver grob source)
            (ly:grob-set-property! grob 'output-attributes
              (musnim--role-attrs "key" staff #f)))
           ((bar-line-interface engraver grob source)
            (if (eq? (grob::name grob) 'BarLine)
                (ly:grob-set-property! grob 'output-attributes
                  (musnim--role-attrs "barline" staff #f))))
           ((ledger-line-spanner-interface engraver grob source)
            (ly:grob-set-property! grob 'output-attributes
              (musnim--role-attrs "ledger" staff #f))))))))

#(define musnim-voice-engraver
   (lambda (context)
     (let ((staff (musnim--resolve-staff-name context))
           (voice (musnim--resolve-voice-name context)))
       (make-engraver
         (acknowledgers
           ((note-head-interface engraver grob source)
            (let* ((ev (event-cause grob))
                   (ev-id (and ev (ly:event-property ev 'musnim-id)))
                   (ev-staff (and ev (ly:event-property ev 'musnim-staff)))
                   (ev-voice (and ev (ly:event-property ev 'musnim-voice)))
                   (oa (ly:grob-property grob 'output-attributes))
                   (alist-id (and (list? oa) (assoc-ref oa 'data-musnim-id)))
                   (alist-staff (and (list? oa) (assoc-ref oa 'data-musnim-staff)))
                   (alist-voice (and (list? oa) (assoc-ref oa 'data-musnim-voice)))
                   (note-id (cond
                              ((string? ev-id) ev-id)
                              ((string? alist-id) alist-id)
                              (else (musnim--next-note-id))))
                   (eff-staff (cond
                                ((string? ev-staff) ev-staff)
                                ((string? alist-staff) alist-staff)
                                (else staff)))
                   (eff-voice (cond
                                ((string? ev-voice) ev-voice)
                                ((string? alist-voice) alist-voice)
                                (else voice)))
                   (mom (ly:context-current-moment context))
                   (onset (ly:moment-main mom))
                   (dur-obj (and ev (ly:event-property ev 'duration)))
                   (dur (if (ly:duration? dur-obj)
                            (ly:moment-main (ly:duration->moment dur-obj))
                            0))
                   (pitch (and ev (musnim--pitch->string (ly:event-property ev 'pitch))))
                   (measure (ly:context-property context 'currentBarNumber))
                   (seq (+ (length musnim--note-records) 1)))
              (set! musnim--note-meta
                    (cons (cons grob `((id . ,note-id) (staff . ,eff-staff) (voice . ,eff-voice)))
                          musnim--note-meta))
              (set! musnim--note-records
                    (cons `((seq . ,seq)
                            (id . ,note-id)
                            (pitch . ,pitch)
                            (onset . ,onset)
                            (duration . ,dur)
                            (measure . ,measure)
                            (staff . ,eff-staff)
                            (voice . ,eff-voice))
                          musnim--note-records))
              (if (not (procedure? oa))
                  (ly:grob-set-property! grob 'output-attributes
                    (musnim--note-attrs note-id eff-staff eff-voice)))))
           ((rest-interface engraver grob source)
            (let ((nm (grob::name grob)))
              (when (or (eq? nm 'Rest) (eq? nm 'MultiMeasureRest))
                (let* ((ev (event-cause grob))
                       (is-mmr (eq? nm 'MultiMeasureRest))
                       (role (if is-mmr "multi-measure-rest" "rest"))
                       (prefix (if is-mmr "mmr" "r"))
                       (rest-id (musnim--next-rest-id prefix))
                       (mom (ly:context-current-moment context))
                       (onset (ly:moment-main mom))
                       (dur-obj (and ev (ly:event-property ev 'duration)))
                       (dur (if (ly:duration? dur-obj)
                                (ly:moment-main (ly:duration->moment dur-obj))
                                0))
                       (measure (ly:context-property context 'currentBarNumber))
                       (seq (+ (length musnim--rest-records) 1)))
                  (set! musnim--rest-meta
                        (cons (cons grob `((id . ,rest-id) (staff . ,staff) (voice . ,voice)))
                              musnim--rest-meta))
                  (set! musnim--rest-records
                        (cons `((seq . ,seq)
                                (id . ,rest-id)
                                (kind . ,role)
                                (onset . ,onset)
                                (duration . ,dur)
                                (measure . ,measure)
                                (staff . ,staff)
                                (voice . ,voice))
                              musnim--rest-records))
                  (ly:grob-set-property! grob 'output-attributes
                    (musnim--rest-attrs role rest-id staff voice))))))
           ((stem-interface engraver grob source)
            (ly:grob-set-property! grob 'output-attributes
              (musnim--stem-attrs staff voice)))
           ((flag-interface engraver grob source)
            (ly:grob-set-property! grob 'output-attributes
              (musnim--flag-attrs staff voice)))
           ((beam-interface engraver grob source)
            (ly:grob-set-property! grob 'output-attributes
              (musnim--beam-attrs staff voice)))
           ((accidental-interface engraver grob source)
            (if (eq? (grob::name grob) 'Accidental)
                (ly:grob-set-property! grob 'output-attributes
                  (musnim--accidental-attrs staff voice))))
           ((dots-interface engraver grob source)
            (ly:grob-set-property! grob 'output-attributes
              (musnim--dots-attrs staff voice)))
           ((tie-interface engraver grob source)
            (set! musnim--ties (cons grob musnim--ties))
            (ly:grob-set-property! grob 'output-attributes
              (musnim--tie-attrs staff voice)))
           ((slur-interface engraver grob source)
            (if (eq? (grob::name grob) 'Slur)
                (ly:grob-set-property! grob 'output-attributes
                  (musnim--slur-attrs staff voice))))
           ((script-interface engraver grob source)
            (if (eq? (grob::name grob) 'Script)
                (ly:grob-set-property! grob 'output-attributes
                  (musnim--script-attrs staff voice))))
           ((hairpin-interface engraver grob source)
            (ly:grob-set-property! grob 'output-attributes
              (musnim--hairpin-attrs staff voice)))
           ((dynamic-interface engraver grob source)
            (if (eq? (grob::name grob) 'DynamicText)
                (let* ((measure (ly:context-property context 'currentBarNumber))
                       (mom (ly:context-current-moment context))
                       (onset (ly:moment-main mom))
                       (ev (event-cause grob))
                       (txt (or (and ev (musnim--extract-text (ly:event-property ev 'text)))
                                (musnim--extract-text (ly:grob-property grob 'text))))
                       (seq (+ (length musnim--dynamic-records) 1)))
                  (set! musnim--dynamic-records
                        (cons `((seq . ,seq)
                                (grob . ,grob)
                                (text . ,txt)
                                (onset . ,onset)
                                (measure . ,measure)
                                (staff . ,staff)
                                (voice . ,voice))
                              musnim--dynamic-records))
                  (ly:grob-set-property! grob 'output-attributes
                    (musnim--dynamic-attrs staff voice measure)))))
           ((tuplet-bracket-interface engraver grob source)
            (let ((measure (ly:context-property context 'currentBarNumber)))
              (ly:grob-set-property! grob 'output-attributes
                (musnim--tuplet-bracket-attrs staff voice measure))))
           ((tuplet-number-interface engraver grob source)
            (let ((measure (ly:context-property context 'currentBarNumber)))
              (ly:grob-set-property! grob 'output-attributes
                (musnim--tuplet-number-attrs staff voice measure))))
           ((text-script-interface engraver grob source)
            (if (eq? (grob::name grob) 'TextScript)
                (let* ((measure (ly:context-property context 'currentBarNumber))
                       (mom (ly:context-current-moment context))
                       (onset (ly:moment-main mom))
                       (ev (event-cause grob))
                       (txt (or (and ev (musnim--extract-text (ly:event-property ev 'text)))
                                (musnim--extract-text (ly:grob-property grob 'text))))
                       (seq (+ (length musnim--mark-records) 1)))
                  (set! musnim--mark-records
                        (cons `((seq . ,seq)
                                (kind . "text-script")
                                (text . ,txt)
                                (onset . ,onset)
                                (measure . ,measure)
                                (staff . ,staff)
                                (voice . ,voice))
                              musnim--mark-records))
                  (ly:grob-set-property! grob 'output-attributes
                    (musnim--text-script-attrs staff voice measure))))))))))

#(define musnim-lyrics-engraver
   (lambda (context)
     (make-engraver
       (acknowledgers
         ((lyric-syllable-interface engraver grob source)
          (if (eq? (grob::name grob) 'LyricText)
              (let ((measure (ly:context-property context 'currentBarNumber)))
                (ly:grob-set-property! grob 'output-attributes
                  (musnim--lyric-attrs measure)))))
         ((lyric-hyphen-interface engraver grob source)
          (if (eq? (grob::name grob) 'LyricHyphen)
              (let ((measure (ly:context-property context 'currentBarNumber)))
                (ly:grob-set-property! grob 'output-attributes
                  (musnim--lyric-hyphen-attrs measure)))))))))

% --- Public user helpers ---

% Lightweight optional analytical alias: keeps automatic staff/voice/timing.
musnimAlias =
#(define-music-function (note-id music) (string? ly:music?)
   (ly:music-set-property! music 'musnim-id note-id)
   music)

% Explicit note tagging (backwards-compatible with M3.2 scores).
musnimNote =
#(define-music-function (note-id staff voice music) (string? string? string? ly:music?)
   (ly:music-set-property! music 'musnim-id note-id)
   (ly:music-set-property! music 'musnim-staff staff)
   (ly:music-set-property! music 'musnim-voice voice)
   music)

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
       \override Beam.output-attributes = #(musnim--beam-attrs staff voice)
       \override Accidental.output-attributes = #(musnim--accidental-attrs staff voice)
       \override Dots.output-attributes = #(musnim--dots-attrs staff voice)
       \override Tie.output-attributes = #(musnim--tie-attrs staff voice)
       \override Slur.output-attributes = #(musnim--slur-attrs staff voice)
       \override Script.output-attributes = #(musnim--script-attrs staff voice)
       \override Hairpin.output-attributes = #(musnim--hairpin-attrs staff voice)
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
    \consists #musnim-score-engraver
  }
  \context {
    \Staff
    \consists #musnim-staff-engraver
  }
  \context {
    \Voice
    \consists #musnim-voice-engraver
  }
  \context {
    \Lyrics
    \consists #musnim-lyrics-engraver
  }
}

% Opt-in layout with BarNumber enabled (Layer B).
musnimBarNumbers =
\layout {
  \context {
    \Score
    \consists Bar_number_engraver
    \consists #musnim-score-engraver
  }
  \context {
    \Staff
    \consists #musnim-staff-engraver
  }
  \context {
    \Voice
    \consists #musnim-voice-engraver
  }
  \context {
    \Lyrics
    \consists #musnim-lyrics-engraver
  }
}
