//! Simulates the NFA by advancing every live state in lockstep.
//!
//! Each position is processed once and each state is visited at most once per
//! position, so a search costs O(text * program) no matter what the pattern
//! looks like. There is no backtracking and hence no catastrophic case.

use super::ast::{is_word_char, Assertion};
use super::program::{Inst, Program};

/// A live NFA state and the text offset at which its match attempt began.
#[derive(Debug, Clone, Copy)]
struct Thread {
    pc: usize,
    start: usize,
}

/// An ordered set of threads, at most one per state. `stamp[pc]` holds the
/// generation in which `pc` was last inserted, which makes `clear` O(1).
#[derive(Debug, Clone)]
struct ThreadList {
    threads: Vec<Thread>,
    stamp: Vec<u64>,
    generation: u64,
}

impl ThreadList {
    fn new(states: usize) -> ThreadList {
        ThreadList {
            threads: Vec::with_capacity(states),
            stamp: vec![0; states],
            generation: 1,
        }
    }

    fn clear(&mut self) {
        self.threads.clear();
        self.generation += 1;
    }

    /// Mark a state as visited; false if it already was.
    fn visit(&mut self, pc: usize) -> bool {
        let fresh = self.stamp[pc] != self.generation;
        self.stamp[pc] = self.generation;
        fresh
    }
}

/// Reusable scratch memory, so that searching a line does not allocate.
#[derive(Debug, Clone)]
pub struct Cache {
    current: ThreadList,
    next: ThreadList,
    stack: Vec<usize>,
}

impl Cache {
    pub fn new(program: &Program) -> Cache {
        let states = program.insts.len();
        Cache {
            current: ThreadList::new(states),
            next: ThreadList::new(states),
            stack: Vec::new(),
        }
    }
}

/// Find the leftmost-longest match starting at or after `from`, as POSIX
/// requires. With `any` set, return as soon as some match is known to exist;
/// the span is then not meaningful.
///
/// Two invariants make this work without recording histories:
///
/// * Thread lists are ordered by `start`, because older threads are advanced
///   before a new one is seeded. Keeping the first thread to reach a state
///   therefore keeps the leftmost one.
/// * Threads sharing a state have identical futures, so dropping the later
///   starts can never lose the leftmost match.
pub fn find(
    program: &Program,
    cache: &mut Cache,
    text: &[u8],
    from: usize,
    any: bool,
) -> Option<(usize, usize)> {
    let Cache {
        current,
        next,
        stack,
    } = cache;
    current.clear();
    let mut best: Option<(usize, usize)> = None;
    let mut pos = from;

    loop {
        if best.is_none() {
            if current.threads.is_empty() {
                if let Some(first) = &program.first_bytes {
                    // Forget visited states too: an assertion that failed at
                    // the old position may hold at the new one.
                    current.clear();
                    pos += text[pos..].iter().position(|&b| first[b as usize])?;
                }
            }
            follow(program, current, stack, text, 0, pos, pos);
        }

        let (c, width) = decode(text, pos);
        next.clear();
        for thread in &current.threads {
            // Later starts can no longer win once something has matched.
            if best.is_some_and(|(start, _)| thread.start > start) {
                break;
            }
            match &program.insts[thread.pc] {
                Inst::Match => {
                    if any {
                        return Some((thread.start, pos));
                    }
                    // Either further left than `best` or, with an equal
                    // start, longer, because `pos` only grows.
                    best = Some((thread.start, pos));
                }
                inst => {
                    if c.is_some_and(|c| inst.accepts(c)) {
                        let (pc, end) = (thread.pc + 1, pos + width);
                        follow(program, next, stack, text, pc, end, thread.start);
                    }
                }
            }
        }
        std::mem::swap(current, next);

        if pos >= text.len() || (best.is_some() && current.threads.is_empty()) {
            return best;
        }
        pos += width;
    }
}

/// Add `pc` and everything reachable from it by epsilon transitions.
fn follow(
    program: &Program,
    list: &mut ThreadList,
    stack: &mut Vec<usize>,
    text: &[u8],
    pc: usize,
    pos: usize,
    start: usize,
) {
    stack.push(pc);
    while let Some(pc) = stack.pop() {
        if !list.visit(pc) {
            continue;
        }
        match &program.insts[pc] {
            Inst::Jump(target) => stack.push(*target),
            Inst::Split(a, b) => stack.extend([*b, *a]),
            Inst::Assert(assertion) => {
                if holds(*assertion, text, pos) {
                    stack.push(pc + 1);
                }
            }
            _ => list.threads.push(Thread { pc, start }),
        }
    }
}

fn holds(assertion: Assertion, text: &[u8], pos: usize) -> bool {
    let before = decode_before(text, pos).is_some_and(is_word_char);
    let after = decode(text, pos).0.is_some_and(is_word_char);
    assertion.holds(pos == 0, pos == text.len(), before, after)
}

/// Decode the character at `pos`. Bytes that are not valid UTF-8 are reported
/// as `None` with width 1: nothing matches them, but the search carries on.
#[inline]
pub fn decode(text: &[u8], pos: usize) -> (Option<char>, usize) {
    let Some(&lead) = text.get(pos) else {
        return (None, 0);
    };
    let width = match lead {
        0..=0x7f => return (Some(lead as char), 1),
        0xc2..=0xdf => 2,
        0xe0..=0xef => 3,
        0xf0..=0xf4 => 4,
        _ => return (None, 1),
    };
    let decoded = text
        .get(pos..pos + width)
        .and_then(|bytes| std::str::from_utf8(bytes).ok())
        .and_then(|s| s.chars().next());
    match decoded {
        Some(c) => (Some(c), width),
        None => (None, 1),
    }
}

/// Decode the character that ends exactly at `pos`.
fn decode_before(text: &[u8], pos: usize) -> Option<char> {
    (1..=4.min(pos)).find_map(|back| match decode(text, pos - back) {
        (Some(c), width) if width == back => Some(c),
        _ => None,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn decoding_handles_invalid_and_truncated_input() {
        let text = "é€😀".as_bytes();
        assert_eq!(decode(text, 0), (Some('é'), 2));
        assert_eq!(decode(text, 2), (Some('€'), 3));
        assert_eq!(decode(text, 5), (Some('😀'), 4));
        assert_eq!(decode(text, 9), (None, 0));
        assert_eq!(decode(&text[..7], 5), (None, 1)); // cut off mid-character
        assert_eq!(decode(b"\xff", 0), (None, 1));
        assert_eq!(decode_before(text, 9), Some('😀'));
        assert_eq!(decode_before(text, 2), Some('é'));
        assert_eq!(decode_before(b"a\x80", 2), None);
        assert_eq!(decode_before(b"a", 0), None);
    }
}
