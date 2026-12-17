use std::io::{self, Write};
use std::process::ExitCode;

use grepr::{app, cli};

fn main() -> ExitCode {
    let command = match cli::parse(std::env::args_os().skip(1)) {
        Ok(command) => command,
        Err(message) => {
            eprintln!("grepr: {message}\nTry 'grepr --help' for more information.");
            return ExitCode::from(2);
        }
    };

    let result = match command {
        cli::Command::Help => io::stdout().write_all(cli::HELP.as_bytes()).map(|()| 0),
        cli::Command::Version => {
            writeln!(io::stdout(), "grepr {}", env!("CARGO_PKG_VERSION")).map(|()| 0)
        }
        cli::Command::Search(options) => app::run(&options),
    };

    match result {
        Ok(status) => ExitCode::from(status),
        // The reader went away (`grepr x | head`): stop quietly. We only get
        // here if output was produced, so a line had been selected.
        Err(e) if e.kind() == io::ErrorKind::BrokenPipe => ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("grepr: write error: {e}");
            ExitCode::from(2)
        }
    }
}
