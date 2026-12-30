//! A desktop-owned service. No discovery via PATH or user-supplied executable paths.
use std::io::{self, BufRead, BufReader};
use std::path::Path;
use std::process::{Child, Command, Stdio};
use std::sync::mpsc;
use std::time::Duration;

pub struct Service {
    child: Child,
    replies: mpsc::Receiver<String>,
    pub port: u16,
    pub identity: String,
}

impl Service {
    pub fn running(&mut self) -> bool {
        matches!(self.child.try_wait(), Ok(None))
    }

    #[cfg(feature = "personal")]
    pub fn request(&mut self, data: serde_json::Value) -> Result<serde_json::Value, String> {
        use std::io::Write;
        let pipe = self.child.stdin.as_mut().ok_or("Service stopped")?;
        writeln!(pipe, "{data}").map_err(|_| "Service unavailable")?;
        let reply = self
            .replies
            .recv_timeout(Duration::from_secs(30))
            .map_err(|_| {
                self.child.stdin.take();
                "Service not responding. Check storage and restart the app."
            })?;
        serde_json::from_str(&reply).map_err(|_| "Invalid service response".to_string())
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
        let (send, replies) = mpsc::channel();
        let mut service = Self {
            replies,
            child,
            port: 0,
            identity: String::new(),
        };
        std::thread::spawn(move || {
            for line in BufReader::new(stdout).lines().map_while(Result::ok) {
                if send.send(line).is_err() {
                    break;
                }
            }
        });
        let failure = || io::Error::other("Personal service did not start");
        // Large catalogs may need a verified pre-migration snapshot.
        let line = service
            .replies
            .recv_timeout(Duration::from_secs(600))
            .map_err(|_| failure())?;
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
