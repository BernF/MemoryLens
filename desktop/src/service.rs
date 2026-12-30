//! A desktop-owned service. No discovery via PATH or user-supplied executable paths.
use std::io::{self, BufRead, BufReader};
use std::path::Path;
use std::process::{Child, Command, Stdio};
use std::sync::mpsc;
use std::time::Duration;

pub struct Service {
    child: Child,
    pub port: u16,
    pub identity: String,
}

impl Service {
    pub fn running(&mut self) -> bool {
        matches!(self.child.try_wait(), Ok(None))
    }

    pub fn start(directory: &Path) -> io::Result<Self> {
        let program = directory.join(if cfg!(windows) {
            "personal.exe"
        } else {
            "personal"
        });
        let mut command = Command::new(program);
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            command.creation_flags(0x08000000); // CREATE_NO_WINDOW
        }
        let mut child = command
            .current_dir(directory)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .spawn()?;
        let stdout = child.stdout.take().unwrap();
        let mut service = Self {
            child,
            port: 0,
            identity: String::new(),
        };
        let (send, receive) = mpsc::channel();
        std::thread::spawn(move || {
            let _ = send.send(BufReader::new(stdout).lines().next());
        });
        let failure = || io::Error::other("Personal service did not start");
        let line = receive
            .recv_timeout(Duration::from_secs(30))
            .map_err(|_| failure())?
            .ok_or_else(failure)??;
        let (port, id) = line.split_once(' ').ok_or_else(failure)?;
        service.port = port.parse().map_err(|_| failure())?;
        if service.port < 1024 || id.len() != 32 || !id.bytes().all(|b| b.is_ascii_hexdigit()) {
            return Err(failure());
        }
        service.identity = id.to_string();
        Ok(service)
    }
}

impl Drop for Service {
    fn drop(&mut self) {
        drop(self.child.stdin.take());
        for _ in 0..50 {
            if let Ok(Some(_)) = self.child.try_wait() {
                return;
            }
            std::thread::sleep(Duration::from_millis(100));
        }
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}
