// Recursive Fibonacci and a memo-free iterative version using while.
let fib = fn(n) {
  if (n < 2) { return n; }
  fib(n - 1) + fib(n - 2)
};

let fibIter = fn(n) {
  let a = 0; let b = 1; let i = 0;
  while (i < n) {
    let t = a + b;
    a = b; b = t; i = i + 1;
  }
  a
};

puts("fib(20) =", fib(20));
puts("fibIter(50) =", fibIter(50));
