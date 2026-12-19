;; Lazy infinite streams and the sieve of Eratosthenes (SICP 3.5).
(define (ints-from n) (cons-stream n (ints-from (+ n 1))))
(define (stream-filter pred s)
  (if (pred (stream-car s))
      (cons-stream (stream-car s) (stream-filter pred (stream-cdr s)))
      (stream-filter pred (stream-cdr s))))
(define (sieve s)
  (cons-stream
    (stream-car s)
    (sieve (stream-filter (lambda (x) (not (= 0 (remainder x (stream-car s)))))
                          (stream-cdr s)))))
(display "first 15 primes: ")
(display (stream-take (sieve (ints-from 2)) 15))
(newline)

;; A macro: while loop built from a named let.
(define-macro (while cond . body)
  (let ((loop (gensym)))
    `(let ,loop () (when ,cond ,@body (,loop)))))
(define i 0)
(while (< i 3) (display "tick ") (display i) (newline) (set! i (+ i 1)))
