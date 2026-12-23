use fractal::fractal::{in_main_cardioid_or_bulb, Escape};
use fractal::image::{adler32, crc32, zlib_stored, PNG_SIGNATURE};
use fractal::render::{auto_max_iter, render_iterations};
use fractal::{ascii, render, render_serial, Fractal, Image, Kind, Palette, Viewport};

fn approx(a: f64, b: f64) -> bool {
    (a - b).abs() < 1e-12
}

// ---------- viewport ----------

#[test]
fn pixel_round_trip() {
    let v = Viewport::new(-0.5, 0.25, 2.0, 160, 90);
    for &(x, y) in &[(0, 0), (159, 89), (80, 45), (13, 77)] {
        let (re, im) = v.pixel_to_complex(x, y);
        let (px, py) = v.complex_to_pixel(re, im);
        assert!((px - x as f64).abs() < 1e-9 && (py - y as f64).abs() < 1e-9);
    }
}

#[test]
fn pixels_are_square_and_axis_is_flipped() {
    let v = Viewport::new(0.0, 0.0, 2.0, 200, 100);
    assert!(approx(v.span_re(), 4.0));
    let (_, top) = v.pixel_to_complex(0, 0);
    let (_, bottom) = v.pixel_to_complex(0, 99);
    assert!(top > 0.0 && bottom < 0.0, "row 0 must be the top (positive imaginary)");
}

#[test]
fn zoom_at_keeps_point_under_cursor_fixed() {
    let v = Viewport::new(-0.5, 0.0, 2.5, 400, 300);
    let (px, py) = (37.0, 211.0);
    let before = v.pixel_to_complex(37, 211);
    let z = v.zoom_at(px, py, 8.0);
    let after = z.pixel_to_complex(37, 211);
    assert!((before.0 - after.0).abs() < 1e-12 && (before.1 - after.1).abs() < 1e-12);
    assert!(approx(z.span, 2.5 / 8.0));
    assert!(approx(z.magnification(), 8.0));
}

#[test]
fn zoom_in_then_out_is_identity() {
    let v = Viewport::new(0.3, -0.2, 1.0, 10, 10);
    let w = v.zoom(4.0).zoom(0.25);
    assert!(approx(w.span, v.span) && w.center_re == v.center_re);
}

#[test]
fn pan_moves_by_pixel_size() {
    let v = Viewport::new(0.0, 0.0, 1.0, 100, 100);
    let p = v.pan_pixels(10.0, 20.0);
    assert!(approx(p.center_re, 0.1) && approx(p.center_im, -0.2));
}

#[test]
fn precision_limit_detected_only_when_deep() {
    let v = Viewport::new(-0.75, 0.1, 2.5, 800, 600);
    assert!(!v.near_precision_limit());
    assert!(v.zoom(1e14).near_precision_limit());
}

// ---------- escape-time iteration ----------

#[test]
fn known_mandelbrot_members() {
    let f = Fractal::new(Kind::Mandelbrot, 1000);
    // 0, -1 (period 2), i (Misiurewicz point, preperiodic), -2 (tip), -0.12+0.75i (period-3 bulb)
    for &(re, im) in &[(0.0, 0.0), (-1.0, 0.0), (0.0, 1.0), (-2.0, 0.0), (-0.12, 0.75)] {
        assert!(f.escape(re, im).is_inside(), "({re},{im}) should be inside");
    }
}

#[test]
fn known_non_members_escape_quickly() {
    let f = Fractal::new(Kind::Mandelbrot, 1000);
    for &(re, im) in &[(1.0, 0.0), (0.5, 0.5), (-2.1, 0.0), (0.0, 1.1)] {
        match f.escape(re, im) {
            Escape::Escaped(nu) => assert!(nu < 50.0, "({re},{im}) took {nu}"),
            Escape::Inside => panic!("({re},{im}) should escape"),
        }
    }
}

#[test]
fn cardioid_and_bulb_shortcut_matches_iteration() {
    // The closed-form test must never claim a point that iteration says escapes.
    let mut claimed = 0;
    for i in 0..200 {
        for j in 0..200 {
            let re = -2.0 + 2.5 * i as f64 / 199.0;
            let im = -1.25 + 2.5 * j as f64 / 199.0;
            if in_main_cardioid_or_bulb(re, im) {
                claimed += 1;
                // Plain iteration, bypassing the shortcut.
                let (mut zr, mut zi) = (0.0f64, 0.0f64);
                for _ in 0..2000 {
                    let t = zr * zr - zi * zi + re;
                    zi = 2.0 * zr * zi + im;
                    zr = t;
                }
                assert!(zr * zr + zi * zi <= 4.0, "shortcut wrong at ({re},{im})");
            }
        }
    }
    assert!(claimed > 5000, "shortcut should cover a large area, got {claimed}");
}

#[test]
fn smooth_count_is_continuous_along_a_ray() {
    // Walk outward along the real axis from 0.26: smooth counts should change
    // gradually, never jumping by a whole band between neighbours.
    let f = Fractal::new(Kind::Mandelbrot, 5000);
    let mut prev: Option<f64> = None;
    for k in 0..400 {
        let re = 0.3 + k as f64 * 0.0025;
        if let Escape::Escaped(nu) = f.escape(re, 0.0) {
            if let Some(p) = prev {
                assert!((p - nu).abs() < 1.0, "jump {p} -> {nu} at {re}");
                assert!(nu <= p + 1e-9, "count should decrease moving away from the set");
            }
            prev = Some(nu);
        }
    }
}

#[test]
fn julia_set_is_symmetric_under_negation() {
    // z² + k is invariant under z → −z, so J is point-symmetric about 0.
    let f = Fractal::new(Kind::Julia { k_re: -0.8, k_im: 0.156 }, 500);
    for &(re, im) in &[(0.1, 0.2), (-0.7, 0.05), (1.2, -0.3), (0.33, 0.44)] {
        assert_eq!(f.escape(re, im), f.escape(-re, -im));
    }
}

#[test]
fn burning_ship_differs_from_mandelbrot() {
    let m = Fractal::new(Kind::Mandelbrot, 200);
    let b = Fractal::new(Kind::BurningShip, 200);
    let v = Viewport::new(-0.5, -0.5, 3.0, 40, 30);
    assert_ne!(render_serial(&m, &v), render_serial(&b, &v));
    // -0.5-0.5i sits in the ship's hull; the abs-fold makes the ship's
    // interior differ from the Mandelbrot set (0.5+0.5i escapes there).
    assert!(b.escape(-0.5, -0.5).is_inside());
    assert!(!m.escape(0.5, 0.5).is_inside());
}

#[test]
fn kind_parsing() {
    assert_eq!(Kind::parse("Mandelbrot", (0.0, 0.0)), Some(Kind::Mandelbrot));
    assert_eq!(Kind::parse("ship", (0.0, 0.0)), Some(Kind::BurningShip));
    assert_eq!(Kind::parse("julia", (0.1, 0.2)), Some(Kind::Julia { k_re: 0.1, k_im: 0.2 }));
    assert_eq!(Kind::parse("nope", (0.0, 0.0)), None);
}

// ---------- parallel renderer ----------

#[test]
fn parallel_render_matches_serial_for_any_thread_count() {
    let f = Fractal::new(Kind::Mandelbrot, 300);
    let v = Viewport::new(-0.743, 0.131, 0.05, 97, 61); // odd sizes on purpose
    let reference = render_serial(&f, &v);
    for threads in [1, 2, 3, 4, 8, 61, 500] {
        let (got, stats) = render_iterations(&f, &v, threads);
        assert_eq!(got, reference, "mismatch with {threads} threads");
        assert_eq!(stats.rows_per_thread.iter().sum::<usize>(), v.height);
        assert_eq!(stats.threads, threads.min(v.height));
    }
}

#[test]
fn render_stats_are_consistent() {
    let f = Fractal::new(Kind::Mandelbrot, 100);
    let v = Viewport::mandelbrot_default(64, 48);
    let (iters, stats) = render_iterations(&f, &v, 4);
    assert_eq!(stats.inside_pixels, iters.iter().filter(|e| e.is_inside()).count());
    assert!(stats.inside_pixels > 0 && stats.inside_pixels < 64 * 48);
    assert!(stats.total_iterations >= stats.inside_pixels as u64 * 100);
}

#[test]
fn colored_render_is_deterministic_and_black_inside() {
    let f = Fractal::new(Kind::Mandelbrot, 200);
    let v = Viewport::new(-0.5, 0.0, 2.5, 50, 40);
    let (a, _) = render(&f, &v, Palette::Rainbow, 1);
    let (b, _) = render(&f, &v, Palette::Rainbow, 4);
    assert_eq!(a, b);
    // Pixel nearest the origin lies in the main cardioid.
    let (px, py) = v.complex_to_pixel(0.0, 0.0);
    assert_eq!(a.get(px.round() as usize, py.round() as usize), [0, 0, 0]);
}

#[test]
fn auto_iterations_grow_with_zoom() {
    let v = Viewport::mandelbrot_default(10, 10);
    let a = auto_max_iter(&v, 200);
    let b = auto_max_iter(&v.zoom(1e3), 200);
    let c = auto_max_iter(&v.zoom(1e9), 200);
    assert_eq!(a, 200);
    assert!(a < b && b < c);
}

#[test]
fn palettes() {
    for p in [Palette::Rainbow, Palette::Fire, Palette::Gray] {
        assert_eq!(p.color(Escape::Inside, 100), [0, 0, 0]);
    }
    let lo = Palette::Gray.color(Escape::Escaped(1.0), 100);
    let hi = Palette::Gray.color(Escape::Escaped(90.0), 100);
    assert!(hi[0] > lo[0]);
    assert_eq!(Palette::parse("GREY"), Some(Palette::Gray));
    assert_eq!(Palette::parse("x"), None);
}

#[test]
fn ascii_preview_has_requested_shape() {
    let f = Fractal::new(Kind::Mandelbrot, 100);
    let s = ascii::render_ascii(&f, &Viewport::mandelbrot_default(1, 1), 60, 20, 2);
    let lines: Vec<&str> = s.lines().collect();
    assert_eq!(lines.len(), 20);
    assert!(lines.iter().all(|l| l.chars().count() == 60));
    assert!(s.contains('@'), "the set should be visible");
}

// ---------- image encoding ----------

#[test]
fn checksums_match_reference_values() {
    // Standard check values for "123456789".
    assert_eq!(crc32(b"123456789"), 0xCBF4_3926);
    assert_eq!(adler32(b"Wikipedia"), 0x11E6_0398);
    assert_eq!(adler32(b""), 1);
}

/// Minimal inflater for stored blocks only – enough to verify our encoder.
fn inflate_stored(z: &[u8]) -> Vec<u8> {
    assert_eq!(z[0] & 0x0F, 8, "deflate method");
    assert_eq!(((z[0] as u16) << 8 | z[1] as u16) % 31, 0, "FCHECK");
    let mut i = 2;
    let mut out = Vec::new();
    loop {
        let header = z[i];
        assert_eq!(header >> 1, 0, "stored block expected");
        let len = u16::from_le_bytes([z[i + 1], z[i + 2]]);
        let nlen = u16::from_le_bytes([z[i + 3], z[i + 4]]);
        assert_eq!(len, !nlen);
        out.extend_from_slice(&z[i + 5..i + 5 + len as usize]);
        i += 5 + len as usize;
        if header & 1 == 1 {
            break;
        }
    }
    let adler = u32::from_be_bytes(z[i..i + 4].try_into().unwrap());
    assert_eq!(adler, adler32(&out));
    assert_eq!(i + 4, z.len());
    out
}

#[test]
fn zlib_stored_round_trips_across_block_boundaries() {
    for n in [0usize, 1, 65_535, 65_536, 200_000] {
        let data: Vec<u8> = (0..n).map(|i| (i * 31 % 251) as u8).collect();
        assert_eq!(inflate_stored(&zlib_stored(&data)), data, "n = {n}");
    }
}

#[test]
fn png_structure_is_valid() {
    let mut img = Image::new(3, 2);
    img.set(0, 0, [255, 0, 0]);
    img.set(2, 1, [1, 2, 3]);
    let mut buf = Vec::new();
    img.write_png(&mut buf).unwrap();
    assert_eq!(&buf[..8], &PNG_SIGNATURE);

    // Walk the chunks, verifying every CRC.
    let mut i = 8;
    let mut kinds = Vec::new();
    let mut idat = Vec::new();
    while i < buf.len() {
        let len = u32::from_be_bytes(buf[i..i + 4].try_into().unwrap()) as usize;
        let kind = &buf[i + 4..i + 8];
        let data = &buf[i + 8..i + 8 + len];
        let crc = u32::from_be_bytes(buf[i + 8 + len..i + 12 + len].try_into().unwrap());
        assert_eq!(crc, crc32(&buf[i + 4..i + 8 + len]));
        if kind == b"IHDR" {
            assert_eq!(u32::from_be_bytes(data[0..4].try_into().unwrap()), 3);
            assert_eq!(u32::from_be_bytes(data[4..8].try_into().unwrap()), 2);
        }
        if kind == b"IDAT" {
            idat.extend_from_slice(data);
        }
        kinds.push(String::from_utf8_lossy(kind).to_string());
        i += 12 + len;
    }
    assert_eq!(kinds, ["IHDR", "IDAT", "IEND"]);
    let raw = inflate_stored(&idat);
    assert_eq!(raw.len(), 2 * (1 + 9));
    assert_eq!(&raw[0..4], &[0, 255, 0, 0]); // filter byte + first pixel
    assert_eq!(&raw[17..20], &[1, 2, 3]);
}

#[test]
fn ppm_header_and_size() {
    let img = Image::new(4, 3);
    let mut buf = Vec::new();
    img.write_ppm(&mut buf).unwrap();
    let header = b"P6\n4 3\n255\n";
    assert_eq!(&buf[..header.len()], header);
    assert_eq!(buf.len(), header.len() + 4 * 3 * 3);
}
