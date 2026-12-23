//! Command-line front end.
//!
//! ```text
//! fractal render  [opts] -o out.png        render one image
//! fractal zoom    [opts] --frames N --factor F --dir frames/
//! fractal ascii   [opts]                   print a text preview
//! fractal explore [opts]                   interactive terminal explorer
//! fractal bench   [opts]                   compare thread counts
//! ```

use std::collections::HashMap;
use std::io::{self, BufRead, Write};
use std::path::PathBuf;
use std::process::ExitCode;

use fractal::render::{auto_max_iter, default_threads};
use fractal::{ascii, render, Fractal, Kind, Palette, Viewport};

const USAGE: &str = "\
usage: fractal <render|zoom|ascii|explore|bench> [options]

common options:
  --kind mandelbrot|julia|ship   fractal family            (default mandelbrot)
  --julia RE,IM                  Julia constant            (default -0.8,0.156)
  --center RE,IM                 view centre               (default -0.5,0)
  --span H                       view height in the plane  (default 2.5)
  --size WxH                     output size in pixels     (default 800x600)
  --iter N                       max iterations            (default: auto from zoom)
  --palette rainbow|fire|gray    colour scheme             (default rainbow)
  --threads N                    worker threads            (default: all cores)

render:  -o FILE  (.png or .ppm, default mandelbrot.png)
zoom:    --frames N (30)  --factor F per frame (1.15)  --dir DIR (frames)
ascii:   --cols N (100)  --rows N (40)
";

/// Parsed `--key value` options.
struct Opts(HashMap<String, String>);

impl Opts {
    fn parse(args: &[String]) -> Result<Self, String> {
        let mut map = HashMap::new();
        let mut it = args.iter();
        while let Some(a) = it.next() {
            let key = a
                .strip_prefix("--")
                .or_else(|| a.strip_prefix('-'))
                .ok_or_else(|| format!("unexpected argument '{a}'"))?;
            let val = it.next().ok_or_else(|| format!("missing value for '{a}'"))?;
            map.insert(key.to_string(), val.clone());
        }
        Ok(Opts(map))
    }

    fn get<T: std::str::FromStr>(&self, key: &str, default: T) -> Result<T, String> {
        match self.0.get(key) {
            None => Ok(default),
            Some(v) => v.parse().map_err(|_| format!("invalid value for --{key}: '{v}'")),
        }
    }

    fn pair(&self, key: &str, sep: char, default: (f64, f64)) -> Result<(f64, f64), String> {
        match self.0.get(key) {
            None => Ok(default),
            Some(v) => parse_pair(v, sep).ok_or_else(|| format!("invalid value for --{key}: '{v}'")),
        }
    }
}

fn parse_pair(s: &str, sep: char) -> Option<(f64, f64)> {
    let (a, b) = s.split_once(sep)?;
    Some((a.trim().parse().ok()?, b.trim().parse().ok()?))
}

/// Everything needed to render, built from the common options.
struct Setup {
    kind: Kind,
    view: Viewport,
    iter_override: Option<u32>,
    palette: Palette,
    threads: usize,
}

impl Setup {
    fn from_opts(o: &Opts) -> Result<Self, String> {
        let julia = o.pair("julia", ',', (-0.8, 0.156))?;
        let kind_name: String = o.get("kind", "mandelbrot".to_string())?;
        let kind = Kind::parse(&kind_name, julia).ok_or(format!("unknown fractal kind '{kind_name}'"))?;
        // Julia sets are centred at the origin; others at the classic view.
        let default_center = if matches!(kind, Kind::Mandelbrot) { (-0.5, 0.0) } else if matches!(kind, Kind::BurningShip) { (-0.4, -0.5) } else { (0.0, 0.0) };
        let (cr, ci) = o.pair("center", ',', default_center)?;
        let span: f64 = o.get("span", if matches!(kind, Kind::Mandelbrot) { 2.5 } else { 3.0 })?;
        let (w, h) = match o.0.get("size") {
            None => (800usize, 600usize),
            Some(s) => {
                let (a, b) = s.split_once('x').ok_or(format!("invalid --size '{s}'"))?;
                (a.parse().map_err(|_| "bad width")?, b.parse().map_err(|_| "bad height")?)
            }
        };
        if w == 0 || h == 0 || span.is_nan() || span <= 0.0 {
            return Err("size and span must be positive".into());
        }
        let iter_override = match o.0.get("iter") {
            None => None,
            Some(_) => Some(o.get::<u32>("iter", 0)?.max(1)),
        };
        let pal_name: String = o.get("palette", "rainbow".to_string())?;
        let palette = Palette::parse(&pal_name).ok_or(format!("unknown palette '{pal_name}'"))?;
        let threads = o.get("threads", default_threads())?.max(1);
        Ok(Setup { kind, view: Viewport::new(cr, ci, span, w, h), iter_override, palette, threads })
    }

    fn fractal_for(&self, view: &Viewport) -> Fractal {
        Fractal::new(self.kind, self.iter_override.unwrap_or_else(|| auto_max_iter(view, 200)))
    }
}

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let Some(cmd) = args.first() else {
        eprint!("{USAGE}");
        return ExitCode::from(2);
    };
    if cmd == "-h" || cmd == "--help" || cmd == "help" {
        print!("{USAGE}");
        return ExitCode::SUCCESS;
    }
    let result = Opts::parse(&args[1..]).and_then(|o| match cmd.as_str() {
        "render" => cmd_render(&o),
        "zoom" => cmd_zoom(&o),
        "ascii" => cmd_ascii(&o),
        "explore" => cmd_explore(&o),
        "bench" => cmd_bench(&o),
        other => Err(format!("unknown command '{other}'\n\n{USAGE}")),
    });
    match result {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("error: {e}");
            ExitCode::FAILURE
        }
    }
}

fn cmd_render(o: &Opts) -> Result<(), String> {
    let s = Setup::from_opts(o)?;
    let out = PathBuf::from(o.get("o", "mandelbrot.png".to_string())?);
    let f = s.fractal_for(&s.view);
    let (img, stats) = render(&f, &s.view, s.palette, s.threads);
    img.save(&out).map_err(|e| format!("writing {}: {e}", out.display()))?;
    println!(
        "wrote {} ({}x{}, {} iter max) in {:.1?} on {} threads; rows/thread {:?}",
        out.display(), s.view.width, s.view.height, f.max_iter, stats.elapsed, stats.threads, stats.rows_per_thread
    );
    warn_precision(&s.view);
    Ok(())
}

fn cmd_zoom(o: &Opts) -> Result<(), String> {
    let s = Setup::from_opts(o)?;
    let frames: usize = o.get("frames", 30)?;
    let factor: f64 = o.get("factor", 1.15)?;
    if factor.is_nan() || factor <= 0.0 {
        return Err("--factor must be positive".into());
    }
    let dir = PathBuf::from(o.get("dir", "frames".to_string())?);
    std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    let mut view = s.view;
    for i in 0..frames {
        // Iterations grow with depth unless the user pinned them.
        let f = s.fractal_for(&view);
        let (img, stats) = render(&f, &view, s.palette, s.threads);
        let path = dir.join(format!("frame_{i:04}.png"));
        img.save(&path).map_err(|e| e.to_string())?;
        println!("{} mag {:>10.3e} iter {:>6} {:>8.1?}", path.display(), view.magnification(), f.max_iter, stats.elapsed);
        view = view.zoom(factor);
    }
    warn_precision(&view);
    println!("tip: ffmpeg -framerate 24 -i {}/frame_%04d.png zoom.mp4", dir.display());
    Ok(())
}

fn cmd_ascii(o: &Opts) -> Result<(), String> {
    let s = Setup::from_opts(o)?;
    let cols: usize = o.get("cols", 100)?;
    let rows: usize = o.get("rows", 40)?;
    let f = s.fractal_for(&s.view);
    print!("{}", ascii::render_ascii(&f, &s.view, cols.max(1), rows.max(1), s.threads));
    Ok(())
}

/// A tiny REPL: navigate with single-letter commands, each followed by Enter.
fn cmd_explore(o: &Opts) -> Result<(), String> {
    let s = Setup::from_opts(o)?;
    let (cols, rows): (usize, usize) = (o.get::<usize>("cols", 100)?.max(1), o.get::<usize>("rows", 36)?.max(1));
    let mut view = s.view;
    let stdin = io::stdin();
    let mut lines = stdin.lock().lines();
    loop {
        let f = s.fractal_for(&view);
        print!("{}", ascii::render_ascii(&f, &view, cols, rows, s.threads));
        println!(
            "centre {:+.12}{:+.12}i  span {:.3e}  mag {:.2e}  iter {}",
            view.center_re, view.center_im, view.span, view.magnification(), f.max_iter
        );
        print!("[w/a/s/d] pan  [+/-] zoom  [p FILE] save png  [q] quit > ");
        io::stdout().flush().ok();
        let Some(Ok(line)) = lines.next() else { break };
        let line = line.trim();
        // Pan by a quarter of the visible height in complex units.
        let step = view.span / 4.0;
        match line.split_whitespace().next().unwrap_or("") {
            "w" => view.center_im += step,
            "s" => view.center_im -= step,
            "a" => view.center_re -= step,
            "d" => view.center_re += step,
            "+" | "=" => view = view.zoom(2.0),
            "-" => view = view.zoom(0.5),
            "p" => {
                let path = line.split_whitespace().nth(1).unwrap_or("explore.png");
                let (img, _) = render(&f, &view, s.palette, s.threads);
                match img.save(path.as_ref()) {
                    Ok(()) => println!("saved {path}"),
                    Err(e) => println!("save failed: {e}"),
                }
            }
            "q" => break,
            _ => println!("unknown command"),
        }
        warn_precision(&view);
    }
    Ok(())
}

/// Render the same view with 1, 2, 4, ... threads and report speed-up.
fn cmd_bench(o: &Opts) -> Result<(), String> {
    let s = Setup::from_opts(o)?;
    let f = s.fractal_for(&s.view);
    let max = s.threads.max(default_threads());
    let mut t = 1;
    let mut base = None;
    println!("{}x{} @ {} iter", s.view.width, s.view.height, f.max_iter);
    while t <= max {
        let (_, stats) = fractal::render_iterations(&f, &s.view, t);
        let secs = stats.elapsed.as_secs_f64();
        let b = *base.get_or_insert(secs);
        println!("{t:>3} threads  {:>8.1?}  speed-up {:>5.2}x  rows/thread {:?}", stats.elapsed, b / secs, stats.rows_per_thread);
        t *= 2;
    }
    Ok(())
}

fn warn_precision(view: &Viewport) {
    if view.near_precision_limit() {
        eprintln!("warning: zoom is near f64 precision limit; image will become blocky");
    }
}
