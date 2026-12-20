//! Binary entry point: hands argv and `FIM_KEY` to the library CLI.

use std::io;
use std::process::ExitCode;

fn main() -> ExitCode {
    let argv: Vec<String> = std::env::args().skip(1).collect();
    let argv = if argv.is_empty() {
        vec!["help".to_string()]
    } else {
        argv
    };
    let key = std::env::var("FIM_KEY").ok();
    let code = fim::app::run(
        argv,
        key,
        &mut io::stdout().lock(),
        &mut io::stderr().lock(),
    );
    ExitCode::from(code as u8)
}
