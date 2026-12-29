// map / filter / reduce written in Monkey itself, using recursion and closures.
let map = fn(arr, f) {
  let iter = fn(arr, acc) {
    if (len(arr) == 0) { acc } else { iter(rest(arr), push(acc, f(first(arr)))) }
  };
  iter(arr, [])
};

let filter = fn(arr, pred) {
  let iter = fn(arr, acc) {
    if (len(arr) == 0) { return acc; }
    let x = first(arr);
    iter(rest(arr), if (pred(x)) { push(acc, x) } else { acc })
  };
  iter(arr, [])
};

let reduce = fn(arr, init, f) {
  if (len(arr) == 0) { init } else { reduce(rest(arr), f(init, first(arr)), f) }
};

let nums = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10];
let squares = map(nums, fn(x) { x * x });
let evens = filter(squares, fn(x) { x % 2 == 0 });
puts("squares:", squares);
puts("even squares:", evens);
puts("sum:", reduce(evens, 0, fn(a, b) { a + b }));

let makeCounter = fn() {
  let n = 0;
  fn() { n = n + 1; n }
};
let c = makeCounter();
c(); c();
puts("counter:", c());

let person = {"name": "Ada", "langs": ["Go", "Monkey"], 1815: "born"};
puts(person["name"], "knows", len(person["langs"]), "languages; keys:", keys(person));
