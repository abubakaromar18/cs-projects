/**
 * A library of classic example machines. Each entry includes source text
 * in the description language (see parser.js) and a suggested input.
 */
export const EXAMPLES = {
  'binary-increment': {
    title: 'Binary increment',
    description: 'Adds 1 to a binary number. Scan right to the end, then propagate the carry left.',
    input: '1011',
    source: `# Binary increment: 1011 -> 1100
start: right
accept: done

right 0 -> 0 R right     # walk to the end of the number
right 1 -> 1 R right
right _ -> _ L carry     # fell off the end; step back onto the last digit

carry 1 -> 0 L carry     # 1 + carry = 0, keep carrying
carry 0 -> 1 S done      # 0 + carry = 1, finished
carry _ -> 1 S done      # carried past the top digit: grow the number
`,
  },

  'unary-addition': {
    title: 'Unary addition',
    description: 'Computes m + n in unary: "111+11" becomes "11111".',
    input: '111+11',
    source: `# Unary addition: replace '+' with 1, then erase the final 1
start: scan
accept: done

scan 1 -> 1 R scan
scan + -> 1 R tail       # join the two blocks
tail 1 -> 1 R tail
tail _ -> _ L trim       # reached the end
trim 1 -> _ S done       # remove one surplus 1
`,
  },

  palindrome: {
    title: 'Palindrome checker',
    description: 'Decides whether a string over {a,b} reads the same both ways by repeatedly erasing matching ends.',
    input: 'abbaabba',
    source: `# Palindrome decider over {a, b}
start: q0
accept: yes
reject: no

q0 a -> _ R haveA        # remember the first symbol by state
q0 b -> _ R haveB
q0 _ -> _ S yes          # nothing left: palindrome

haveA * -> * R haveA     # run to the right end
haveA _ -> _ L checkA
haveB * -> * R haveB
haveB _ -> _ L checkB

checkA a -> _ L back     # last symbol matches the first one
checkA b -> b S no
checkA _ -> _ S yes      # odd length: the middle symbol was the last one
checkB b -> _ L back
checkB a -> a S no
checkB _ -> _ S yes

back * -> * L back       # return to the left end
back _ -> _ R q0
`,
  },

  'a-n-b-n': {
    title: 'aⁿbⁿ recognizer',
    description: 'Accepts strings of n a\'s followed by n b\'s — a classic non-regular language.',
    input: 'aaabbb',
    source: `# { a^n b^n : n >= 0 } — mark one a (X) and one b (Y) per pass
start: q0
accept: accept

q0 a -> X R q1           # mark an a
q0 Y -> Y R q3           # no unmarked a's left: verify only Y's remain
q0 _ -> _ S accept       # empty string

q1 a -> a R q1           # skip to the first unmarked b
q1 Y -> Y R q1
q1 b -> Y L q2           # mark it

q2 a -> a L q2           # go back to the leftmost unmarked a
q2 Y -> Y L q2
q2 X -> X R q0

q3 Y -> Y R q3
q3 _ -> _ S accept
# Any missing transition (e.g. a stray b) is an implicit reject.
`,
  },

  'busy-beaver-3': {
    title: '3-state busy beaver',
    description: 'The 3-state, 2-symbol busy beaver champion: writes six 1s on a blank tape, then halts.',
    input: '',
    source: `# 3-state busy beaver (Lin & Rado): 6 ones, 14 steps
blank: 0
start: A
accept: H

A 0 -> 1 R B
A 1 -> 1 R H
B 0 -> 0 R C
B 1 -> 1 R B
C 0 -> 1 L C
C 1 -> 1 L A
`,
  },
};
