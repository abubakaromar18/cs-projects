//! End-to-end tests: run the real `fim` binary against throwaway directories.

use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Command, Output};
use std::sync::atomic::{AtomicUsize, Ordering};

/// A unique temp directory, removed on drop.
struct TempDir(PathBuf);

impl TempDir {
    fn new(tag: &str) -> Self {
        static N: AtomicUsize = AtomicUsize::new(0);
        let p = std::env::temp_dir().join(format!(
            "fim-test-{}-{}-{}",
            tag,
            std::process::id(),
            N.fetch_add(1, Ordering::SeqCst)
        ));
        let _ = fs::remove_dir_all(&p);
        fs::create_dir_all(&p).unwrap();
        TempDir(p)
    }
    fn path(&self) -> &Path {
        &self.0
    }
}

impl Drop for TempDir {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

/// Monitored tree at `<tmp>/root`, baseline at `<tmp>/fim.baseline`.
struct Fixture {
    tmp: TempDir,
}

impl Fixture {
    fn new(tag: &str) -> Self {
        let tmp = TempDir::new(tag);
        let root = tmp.path().join("root");
        fs::create_dir_all(root.join("etc/app")).unwrap();
        fs::write(root.join("etc/app/config.toml"), "port = 8080\n").unwrap();
        fs::write(root.join("etc/hosts"), "127.0.0.1 localhost\n").unwrap();
        fs::write(root.join("README"), "hello\n").unwrap();
        Fixture { tmp }
    }
    fn root(&self) -> PathBuf {
        self.tmp.path().join("root")
    }
    fn baseline(&self) -> PathBuf {
        self.tmp.path().join("fim.baseline")
    }
    fn fim(&self, args: &[&str], key: Option<&str>) -> Output {
        let mut cmd = Command::new(env!("CARGO_BIN_EXE_fim"));
        cmd.args(args).env_remove("FIM_KEY");
        if let Some(k) = key {
            cmd.env("FIM_KEY", k);
        }
        cmd.output().expect("run fim")
    }
    fn init(&self, extra: &[&str], key: Option<&str>) -> Output {
        let root = self.root();
        let b = self.baseline();
        let mut args = vec!["init", root.to_str().unwrap(), "-b", b.to_str().unwrap()];
        args.extend_from_slice(extra);
        self.fim(&args, key)
    }
    fn check(&self, extra: &[&str], key: Option<&str>) -> Output {
        let b = self.baseline();
        let mut args = vec!["check", "-b", b.to_str().unwrap()];
        args.extend_from_slice(extra);
        self.fim(&args, key)
    }
}

fn stdout(o: &Output) -> String {
    String::from_utf8_lossy(&o.stdout).into_owned()
}
fn stderr(o: &Output) -> String {
    String::from_utf8_lossy(&o.stderr).into_owned()
}

#[test]
fn clean_tree_passes() {
    let f = Fixture::new("clean");
    let init = f.init(&[], Some("k"));
    assert!(init.status.success(), "{}", stderr(&init));
    assert!(stdout(&init).contains("3 entries"));

    let out = f.check(&[], Some("k"));
    assert_eq!(out.status.code(), Some(0), "{}", stdout(&out));
    assert!(stdout(&out).contains("OK"));
}

#[test]
fn detects_modification_addition_and_deletion() {
    let f = Fixture::new("changes");
    f.init(&[], Some("k"));
    fs::write(f.root().join("etc/hosts"), "6.6.6.6 bank.example\n").unwrap();
    fs::write(f.root().join("etc/app/backdoor.sh"), "#!/bin/sh\n").unwrap();
    fs::remove_file(f.root().join("README")).unwrap();

    let out = f.check(&[], Some("k"));
    let text = stdout(&out);
    assert_eq!(out.status.code(), Some(1), "{text}");
    assert!(text.contains("modified  etc/hosts"), "{text}");
    assert!(text.contains("added     etc/app/backdoor.sh"), "{text}");
    assert!(text.contains("removed   README"), "{text}");
}

#[test]
fn same_size_same_mtime_content_change_is_caught_by_full_hash() {
    // An attacker preserves size and timestamp; only content hashing notices.
    let f = Fixture::new("stealth");
    f.init(&[], None);
    let path = f.root().join("etc/app/config.toml");
    let mtime = fs::metadata(&path).unwrap().modified().unwrap();
    fs::write(&path, "port = 6666\n").unwrap(); // same length
    fs::File::options()
        .write(true)
        .open(&path)
        .unwrap()
        .set_modified(mtime)
        .unwrap();

    let full = f.check(&[], None);
    assert_eq!(
        full.status.code(),
        Some(1),
        "full hash must catch it: {}",
        stdout(&full)
    );

    // --quick trusts size+mtime and is (by design) fooled — documents the trade-off.
    let quick = f.check(&["--quick"], None);
    assert_eq!(quick.status.code(), Some(0), "{}", stdout(&quick));
}

#[test]
fn rename_is_reported_as_move() {
    let f = Fixture::new("move");
    f.init(&[], None);
    fs::rename(f.root().join("etc/hosts"), f.root().join("etc/hosts.old")).unwrap();
    let text = stdout(&f.check(&[], None));
    assert!(
        text.contains("moved     etc/hosts -> etc/hosts.old"),
        "{text}"
    );
}

#[test]
fn tampered_baseline_exits_3() {
    let f = Fixture::new("tamper");
    f.init(&[], Some("s3cret"));
    // Attacker edits a file and "fixes up" its recorded size in the baseline.
    let text = fs::read_to_string(f.baseline()).unwrap();
    fs::write(f.baseline(), text.replacen("\t20\t", "\t21\t", 1)).unwrap();
    let out = f.check(&[], Some("s3cret"));
    assert_eq!(out.status.code(), Some(3));
    assert!(stderr(&out).contains("seal does not verify"));

    // Wrong key is indistinguishable from tampering.
    f.init(&["--force"], Some("s3cret"));
    assert_eq!(f.check(&[], Some("wrong")).status.code(), Some(3));
}

#[test]
fn ignore_patterns_from_flag_and_file() {
    let f = Fixture::new("ignore");
    fs::write(f.root().join(".fimignore"), "# volatile\n*.log\n").unwrap();
    f.init(&["--ignore", "cache"], None);
    fs::create_dir_all(f.root().join("cache")).unwrap();
    fs::write(f.root().join("cache/blob"), "x").unwrap();
    fs::write(f.root().join("etc/app/app.log"), "noise").unwrap();
    let out = f.check(&[], None);
    assert_eq!(out.status.code(), Some(0), "{}", stdout(&out));
}

#[test]
fn update_accepts_changes() {
    let f = Fixture::new("update");
    f.init(&[], None);
    fs::write(f.root().join("new.txt"), "legit deploy").unwrap();
    assert_eq!(f.check(&[], None).status.code(), Some(1));
    let b = f.baseline();
    let up = f.fim(&["update", "-b", b.to_str().unwrap()], None);
    assert!(
        stdout(&up).contains("1 change(s) accepted"),
        "{}",
        stdout(&up)
    );
    assert_eq!(f.check(&[], None).status.code(), Some(0));
}

#[test]
fn init_refuses_to_overwrite_without_force() {
    let f = Fixture::new("force");
    assert!(f.init(&[], None).status.success());
    assert_eq!(f.init(&[], None).status.code(), Some(2));
    assert!(f.init(&["--force"], None).status.success());
}

#[test]
fn json_report_is_well_formed() {
    let f = Fixture::new("json");
    f.init(&[], Some("k"));
    fs::write(f.root().join("etc/hosts"), "changed\n").unwrap();
    let text = stdout(&f.check(&["--json"], Some("k")));
    assert!(
        text.starts_with('{') && text.trim_end().ends_with('}'),
        "{text}"
    );
    assert!(text.contains("\"seal\":\"hmac\""));
    assert!(
        text.contains("\"type\":\"modified\",\"severity\":\"critical\",\"path\":\"etc/hosts\""),
        "{text}"
    );
    assert!(text.contains("\"violations\":1"));
}

#[test]
fn baseline_inside_root_is_not_self_reported() {
    let f = Fixture::new("inside");
    let root = f.root();
    let b = root.join("fim.baseline");
    let (r, bs) = (root.to_str().unwrap(), b.to_str().unwrap());
    assert!(f.fim(&["init", r, "-b", bs], None).status.success());
    let out = f.fim(&["check", "-b", bs], None);
    assert_eq!(out.status.code(), Some(0), "{}", stdout(&out));
}

#[cfg(unix)]
#[test]
fn permission_escalation_and_symlink_retarget() {
    use std::os::unix::fs::{symlink, PermissionsExt};
    let f = Fixture::new("perms");
    symlink("hosts", f.root().join("etc/link")).unwrap();
    f.init(&[], None);

    fs::set_permissions(f.root().join("README"), fs::Permissions::from_mode(0o4755)).unwrap();
    fs::remove_file(f.root().join("etc/link")).unwrap();
    symlink("/etc/shadow", f.root().join("etc/link")).unwrap();

    let text = stdout(&f.check(&[], None));
    assert!(
        text.contains("[CRIT] modified  README [permissions"),
        "{text}"
    );
    assert!(text.contains("4755"), "{text}");
    assert!(text.contains("modified  etc/link [content"), "{text}");
}

#[test]
fn watch_reports_each_event_once() {
    let f = Fixture::new("watch");
    f.init(&[], None);
    fs::write(f.root().join("dropped.bin"), "evil").unwrap();
    let b = f.baseline();
    let out = f.fim(
        &[
            "watch",
            "-b",
            b.to_str().unwrap(),
            "--interval",
            "0",
            "--count",
            "3",
        ],
        None,
    );
    let text = stdout(&out);
    assert_eq!(out.status.code(), Some(1));
    assert_eq!(text.matches("ALERT").count(), 1, "{text}");
}

#[test]
fn hash_matches_known_vector() {
    let tmp = TempDir::new("hash");
    let p = tmp.path().join("abc.txt");
    fs::write(&p, "abc").unwrap();
    let out = Command::new(env!("CARGO_BIN_EXE_fim"))
        .args(["hash", p.to_str().unwrap()])
        .output()
        .unwrap();
    assert!(stdout(&out)
        .starts_with("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad  "));
}
