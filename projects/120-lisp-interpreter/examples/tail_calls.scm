;; Each loop below runs a million iterations in constant stack space.
(define (sum-to n)
  (let loop ((i 0) (acc 0))
    (if (> i n) acc (loop (+ i 1) (+ acc i)))))
(display "sum 0..1000000 = ") (display (sum-to 1000000)) (newline)

(define (my-even? n) (if (= n 0) #t (my-odd? (- n 1))))
(define (my-odd? n) (if (= n 0) #f (my-even? (- n 1))))
(display "(my-even? 1000001) = ") (display (my-even? 1000001)) (newline)

;; Escape continuation: stop a traversal as soon as we find the answer.
(define (first-negative lst)
  (call/cc (lambda (return)
    (for-each (lambda (x) (when (negative? x) (return x))) lst)
    'none)))
(display "first negative: ") (display (first-negative '(3 8 -2 7 -9))) (newline)
