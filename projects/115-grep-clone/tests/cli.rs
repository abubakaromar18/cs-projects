//! End-to-end tests that run the real binary on real files.

use std::fs;
use std::io::Write;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::atomic::{AtomicU32, Ordering};

/// A directory of fixtures, removed when dropped.
struct Fixture(PathBuf);

impl Fixture {
    fn new(files: &[(&str, &str)]) -> Fixture {
        static NEXT: AtomicU32 = AtomicU32::new(0);
        let id = NEXT.fetch_add(1, Ordering::Relaxed);
        let root = std::env::temp_dir().join(format!("grepr-test-{}-{id}", std::process::id()));
        fs::create_dir_all(&root).unwrap();
        for (name, content) in files {
            let path = root.join(name);
            fs::create_dir_all(path.parent().unwrap()).unwrap();
            fs::write(path, content).unwrap();
        }
        Fixture(root)
    }

    fn run(&self, args: &[&str]) -> Output {
        self.run_with_input(args, "")
    }

    fn run_with_input(&self, args: &[&str], input: &str) -> Output {
        run(env!("CARGO_BIN_EXE_grepr"), &self.0, args, input)
    }
}

impl Drop for Fixture {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

#[derive(Debug, PartialEq)]
struct Output {
    stdout: String,
    stderr: String,
    status: i32,
}

fn run(program: &str, dir: &Path, args: &[&str], input: &str) -> Output {
    let mut child = Command::new(program)
        .args(args)
        .current_dir(dir)
        .env("LC_ALL", "C.UTF-8")
        .env_remove("GREP_COLORS")
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .unwrap();
    // The child may legitimately exit without reading its input.
    let _ = child.stdin.take().unwrap().write_all(input.as_bytes());
    let output = child.wait_with_output().unwrap();
    Output {
        stdout: String::from_utf8_lossy(&output.stdout).into_owned(),
        stderr: String::from_utf8_lossy(&output.stderr).into_owned(),
        status: output.status.code().unwrap(),
    }
}

fn tree() -> Fixture {
    Fixture::new(&[
        ("src/main.rs", "fn main() {\n    helper();\n}\n"),
        ("src/util/mod.rs", "pub fn helper() {}\n"),
        ("src/notes.txt", "helper notes\n"),
        ("target/out.rs", "fn helper() {}\n"),
        (".hidden/x.rs", "helper\n"),
    ])
}

#[test]
fn recursive_search_is_sorted_and_relative() {
    let found = tree().run(&["-rl", "helper"]);
    assert_eq!(
        found.stdout,
        ".hidden/x.rs\nsrc/main.rs\nsrc/notes.txt\nsrc/util/mod.rs\ntarget/out.rs\n"
    );
}

#[test]
fn recursive_filters() {
    let args = [
        "-rn",
        "--include=*.rs",
        "--exclude-dir=target",
        "--no-hidden",
        "helper",
        ".",
    ];
    let found = tree().run(&args);
    assert_eq!(
        found.stdout,
        "./src/main.rs:2:    helper();\n./src/util/mod.rs:1:pub fn helper() {}\n"
    );
    let excluded = tree().run(&["-rc", "--exclude=*.rs", "helper"]);
    assert_eq!(excluded.stdout, "src/notes.txt:1\n");
}

#[cfg(unix)]
#[test]
fn symlink_cycles_are_not_followed() {
    let files = tree();
    std::os::unix::fs::symlink("..", files.0.join("src/loop")).unwrap();
    let found = files.run(&["-rl", "notes"]);
    assert_eq!(found.stdout, "src/notes.txt\n");
}

#[test]
fn reads_standard_input() {
    let files = Fixture::new(&[]);
    let found = files.run_with_input(&["-n", "b+"], "a\nabb\nc");
    assert_eq!((found.stdout.as_str(), found.status), ("2:abb\n", 0));
    let named = files.run_with_input(&["-H", "a", "-"], "a\n");
    assert_eq!(named.stdout, "(standard input):a\n");
}

#[test]
fn exit_statuses() {
    let files = Fixture::new(&[("f", "hello\n")]);
    assert_eq!(files.run(&["hello", "f"]).status, 0);
    assert_eq!(files.run(&["nope", "f"]).status, 1);
    assert_eq!(files.run(&["hello", "f", "missing"]).status, 2);
    assert_eq!(files.run(&["-q", "hello", "missing", "f"]).status, 0);
    assert_eq!(files.run(&["("]).status, 2);
    assert_eq!(files.run(&[]).status, 2);
}

#[test]
fn bad_files_are_reported_but_do_not_stop_the_search() {
    let files = Fixture::new(&[("d/x", "hit\n"), ("f", "hit\n")]);
    let found = files.run(&["hit", "missing", "d", "f"]);
    assert_eq!(found.stdout, "f:hit\n");
    assert!(found
        .stderr
        .contains("grepr: missing: no such file or directory"));
    assert!(found.stderr.contains("grepr: d: is a directory"));
    assert_eq!(files.run(&["-s", "hit", "missing", "f"]).stderr, "");
}

#[test]
fn pattern_errors_show_a_caret() {
    let found = Fixture::new(&[]).run(&["ab(c"]);
    assert_eq!(
        found.stderr,
        "grepr: invalid pattern: unclosed group\n  ab(c\n    ^\n"
    );
}

#[cfg(unix)]
#[test]
fn does_not_search_its_own_output() {
    let files = Fixture::new(&[("a", "x\n")]);
    let out = fs::File::create(files.0.join("out")).unwrap();
    let mut child = Command::new(env!("CARGO_BIN_EXE_grepr"))
        .args(["-rs", "x"])
        .current_dir(&files.0)
        .stdout(out)
        .spawn()
        .unwrap();
    child.wait().unwrap();
    assert_eq!(fs::read_to_string(files.0.join("out")).unwrap(), "a:x\n");
}

#[test]
fn closed_pipe_is_not_an_error() {
    let files = Fixture::new(&[("big", &"line\n".repeat(200_000))]);
    let mut child = Command::new(env!("CARGO_BIN_EXE_grepr"))
        .args(["line", "big"])
        .current_dir(&files.0)
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .unwrap();
    drop(child.stdout.take());
    let output = child.wait_with_output().unwrap();
    assert!(output.status.success());
    assert!(output.stderr.is_empty());
}

/// Run the same command lines through GNU grep and compare stdout (color codes
/// included), stderr and exit status byte for byte. Needs GNU grep 3.5 or later,
/// which is when the binary file notice moved to stderr. Skipped where GNU grep is missing.
#[test]
fn behaves_like_gnu_grep() {
    let version = Command::new("grep").arg("--version").output();
    if !version.is_ok_and(|v| String::from_utf8_lossy(&v.stdout).contains("GNU grep")) {
        eprintln!("skipped: GNU grep not found");
        return;
    }
    let poem = "The quick brown fox\njumps over the lazy dog.\n\nthe end\nfoo_bar foo-bar foobar\n\
                naïve café CAFÉ\n  indented 42 and 1234\naaa\nTHE END (really)\n[x] a.b a+b\n\
                tail the\nno match here\nlast line without newline";
    let files = Fixture::new(&[
        ("poem", poem),
        ("other", "the first\nzip\nzap\nthe last\n"),
        ("empty", ""),
        ("bin", "the x\0\nthe\n"),
        ("dir/inner", "the inner\n"),
    ]);

    let option_sets: &[&[&str]] = &[
        &[],
        &["-n"],
        &["-i"],
        &["-v"],
        &["-c"],
        &["-o"],
        &["-on"],
        &["-w"],
        &["-ow"],
        &["-x"],
        &["-l"],
        &["-L"],
        &["-q"],
        &["-h"],
        &["-a"],
        &["-vc"],
        &["-vl"],
        &["-m2"],
        &["-m1", "-A3"],
        &["-m0"],
        &["-A1"],
        &["-B1"],
        &["-nC2"],
        &["-nA0"],
        &["-nvC1"],
        &["-iC1", "--color=always", "-n"],
        &["-vnC1", "--color=always"],
        &["-o", "--color=always"],
        &["-c", "--color=always"],
        &["-l", "--color=always"],
        &["-rn", "--include=*o*"],
    ];
    let patterns = [
        "the",
        "^the",
        "the$",
        "^$",
        "",
        "fo+",
        "foo|foobar|foo_bar",
        "[[:digit:]]+",
        "[^a-z ]",
        "a{2}",
        "(a|b)[.+]b",
        r"\bfoo\b",
        r"\<a\w*",
        "caf.",
        "é",
        r"\(.*\)",
        ".",
        "x*",
        "(qu|br)[a-z]*",
        "nothing at all",
    ];
    let targets: [&[&str]; 3] = [&["poem"], &["poem", "other", "empty"], &["bin", "other"]];

    let mut compared = 0;
    for options in option_sets {
        for pattern in patterns {
            let given = |flag: char| {
                let has = |o: &&str| !o.starts_with("--") && o.contains(flag);
                options.iter().any(has)
            };
            // Deliberate differences (see the README). GNU's treatment of
            // empty matches under -w is idiosyncratic, and for `-v ''` it
            // exits at once, without even printing the counts of -c.
            if given('w') && ["", "^$", "x*"].contains(&pattern) || given('v') && pattern.is_empty()
            {
                continue;
            }
            for target in targets {
                // In binary files GNU treats NUL bytes as line breaks, and it
                // prints a stray "--" after a suppressed group. Leave out the
                // cases where that shows.
                let quirky = ['v', 'A', 'B', 'C'].into_iter().any(given)
                    || !["the", "^the", "fo+"].contains(&pattern);
                if target.contains(&"bin") && quirky {
                    continue;
                }
                let mut args = options.to_vec();
                args.extend(["-E", "-e", pattern]);
                args.extend(target);
                let ours = files.run(&args);
                let mut theirs = run("grep", &files.0, &args, "");
                theirs.stderr = theirs.stderr.replace("grep:", "grepr:");
                assert_eq!(ours, theirs, "arguments: {args:?}");
                compared += 1;
            }
        }
    }
    assert!(compared > 1000);
}
