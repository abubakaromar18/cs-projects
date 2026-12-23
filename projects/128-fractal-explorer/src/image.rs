//! RGB image buffer with PPM and PNG encoders.
//!
//! The PNG writer is deliberately minimal and dependency-free: it emits
//! zlib streams made of *stored* (uncompressed) DEFLATE blocks. Files are
//! larger than with real compression but valid in every viewer, and the code
//! shows the PNG container format end-to-end: signature, chunks, CRC-32,
//! filter bytes, zlib header and Adler-32 trailer.

use std::io::{self, Write};

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Image {
    pub width: usize,
    pub height: usize,
    /// Row-major RGB triples.
    pub pixels: Vec<u8>,
}

impl Image {
    pub fn new(width: usize, height: usize) -> Self {
        Self { width, height, pixels: vec![0; width * height * 3] }
    }

    pub fn set(&mut self, x: usize, y: usize, rgb: [u8; 3]) {
        let i = (y * self.width + x) * 3;
        self.pixels[i..i + 3].copy_from_slice(&rgb);
    }

    pub fn get(&self, x: usize, y: usize) -> [u8; 3] {
        let i = (y * self.width + x) * 3;
        [self.pixels[i], self.pixels[i + 1], self.pixels[i + 2]]
    }

    /// Binary PPM (P6): a tiny header followed by raw RGB bytes.
    pub fn write_ppm<W: Write>(&self, mut w: W) -> io::Result<()> {
        write!(w, "P6\n{} {}\n255\n", self.width, self.height)?;
        w.write_all(&self.pixels)
    }

    pub fn write_png<W: Write>(&self, mut w: W) -> io::Result<()> {
        w.write_all(&PNG_SIGNATURE)?;

        let mut ihdr = Vec::with_capacity(13);
        ihdr.extend_from_slice(&(self.width as u32).to_be_bytes());
        ihdr.extend_from_slice(&(self.height as u32).to_be_bytes());
        // bit depth 8, colour type 2 (RGB), compression 0, filter 0, no interlace
        ihdr.extend_from_slice(&[8, 2, 0, 0, 0]);
        write_chunk(&mut w, b"IHDR", &ihdr)?;

        // Each scanline is prefixed with filter type 0 (None).
        let stride = self.width * 3;
        let mut raw = Vec::with_capacity((stride + 1) * self.height);
        for row in self.pixels.chunks(stride) {
            raw.push(0);
            raw.extend_from_slice(row);
        }
        write_chunk(&mut w, b"IDAT", &zlib_stored(&raw))?;
        write_chunk(&mut w, b"IEND", &[])
    }

    /// Save, choosing the format from the file extension (default PNG).
    pub fn save(&self, path: &std::path::Path) -> io::Result<()> {
        let file = io::BufWriter::new(std::fs::File::create(path)?);
        match path.extension().and_then(|e| e.to_str()) {
            Some(ext) if ext.eq_ignore_ascii_case("ppm") => self.write_ppm(file),
            _ => self.write_png(file),
        }
    }
}

pub const PNG_SIGNATURE: [u8; 8] = [0x89, b'P', b'N', b'G', b'\r', b'\n', 0x1A, b'\n'];

fn write_chunk<W: Write>(w: &mut W, kind: &[u8; 4], data: &[u8]) -> io::Result<()> {
    w.write_all(&(data.len() as u32).to_be_bytes())?;
    w.write_all(kind)?;
    w.write_all(data)?;
    let mut crc = Crc32::new();
    crc.update(kind);
    crc.update(data);
    w.write_all(&crc.finish().to_be_bytes())
}

/// Wrap `data` in a zlib stream of stored DEFLATE blocks (max 65 535 bytes each).
pub fn zlib_stored(data: &[u8]) -> Vec<u8> {
    let mut out = Vec::with_capacity(data.len() + data.len() / 65_535 * 5 + 16);
    out.extend_from_slice(&[0x78, 0x01]); // CMF/FLG: deflate, 32K window, no dict
    let mut blocks = data.chunks(65_535).peekable();
    if blocks.peek().is_none() {
        out.extend_from_slice(&[1, 0, 0, 0xFF, 0xFF]); // single empty final block
    }
    while let Some(block) = blocks.next() {
        let final_bit = if blocks.peek().is_none() { 1 } else { 0 };
        let len = block.len() as u16;
        out.push(final_bit); // BTYPE=00 (stored)
        out.extend_from_slice(&len.to_le_bytes());
        out.extend_from_slice(&(!len).to_le_bytes());
        out.extend_from_slice(block);
    }
    out.extend_from_slice(&adler32(data).to_be_bytes());
    out
}

/// Adler-32 checksum (RFC 1950).
pub fn adler32(data: &[u8]) -> u32 {
    const MOD: u32 = 65_521;
    let (mut a, mut b) = (1u32, 0u32);
    // 5552 is the largest n such that sums cannot overflow u32 before reducing.
    for chunk in data.chunks(5552) {
        for &byte in chunk {
            a += byte as u32;
            b += a;
        }
        a %= MOD;
        b %= MOD;
    }
    (b << 16) | a
}

/// Table-driven CRC-32 (IEEE 802.3 polynomial, reflected), as used by PNG.
pub struct Crc32 {
    value: u32,
}

const fn make_crc_table() -> [u32; 256] {
    let mut table = [0u32; 256];
    let mut n = 0;
    while n < 256 {
        let mut c = n as u32;
        let mut k = 0;
        while k < 8 {
            c = if c & 1 != 0 { 0xEDB8_8320 ^ (c >> 1) } else { c >> 1 };
            k += 1;
        }
        table[n] = c;
        n += 1;
    }
    table
}

static CRC_TABLE: [u32; 256] = make_crc_table();

impl Crc32 {
    pub fn new() -> Self {
        Self { value: 0xFFFF_FFFF }
    }
    pub fn update(&mut self, data: &[u8]) {
        for &b in data {
            self.value = CRC_TABLE[((self.value ^ b as u32) & 0xFF) as usize] ^ (self.value >> 8);
        }
    }
    pub fn finish(&self) -> u32 {
        self.value ^ 0xFFFF_FFFF
    }
}

impl Default for Crc32 {
    fn default() -> Self {
        Self::new()
    }
}

pub fn crc32(data: &[u8]) -> u32 {
    let mut c = Crc32::new();
    c.update(data);
    c.finish()
}
