use std::env;
use std::fs;
use std::io::{self, BufRead, Write};
use std::process::{Command, Stdio};
use std::thread;
use std::time::Duration;

fn main() {
    let mut request = String::new();
    io::stdin().lock().read_line(&mut request).expect("read request");

    let marker = env::var("RUSTGIS_TEST_CHILD_MARKER").expect("child marker");
    let started = env::var("RUSTGIS_TEST_CHILD_STARTED").expect("started marker");
    let escaped_marker = marker.replace('\'', "''");
    let script = format!(
        "Start-Sleep -Seconds 3; Set-Content -LiteralPath '{}' -Value 'child survived'",
        escaped_marker
    );

    Command::new("powershell.exe")
        .args(["-NoProfile", "-NonInteractive", "-Command", &script])
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .expect("spawn descendant");

    fs::write(started, b"started").expect("write started marker");
    println!(r#"{{"ok":{{"started":true}}}}"#);
    io::stdout().flush().expect("flush response");

    // Stay alive so the test can exercise helper timeout and host cancellation.
    thread::sleep(Duration::from_secs(60));
}
