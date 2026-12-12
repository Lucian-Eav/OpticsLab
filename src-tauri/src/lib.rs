use rand::{rngs::OsRng, RngCore};
use serde::Serialize;
use std::{env, io::{self, BufRead, BufReader}, path::{Path, PathBuf}, process::{Child, Command, Stdio}, sync::{mpsc, Mutex}, thread, time::Duration};
use tauri::{Manager, RunEvent, State, WindowEvent};

#[derive(Clone, Serialize)]
struct BackendConfig { port: u16, token: String }

struct Process(Option<Child>);
impl Process {
    fn stop(&mut self) {
        if let Some(mut child) = self.0.take() {
            #[cfg(windows)]
            {
                use std::os::windows::process::CommandExt;
                let _ = Command::new("taskkill")
                    .args(["/PID", &child.id().to_string(), "/T", "/F"])
                    .stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null())
                    .creation_flags(0x08000000)
                    .status();
            }
            let _ = child.kill();
            let _ = child.wait();
        }
    }
}
impl Drop for Process { fn drop(&mut self) { self.stop(); } }

struct Backend { config: BackendConfig, process: Mutex<Process> }
impl Backend {
    fn stop(&self) { self.process.lock().unwrap_or_else(|e| e.into_inner()).stop(); }
}

#[tauri::command]
fn get_backend_config(state: State<'_, Backend>) -> Result<BackendConfig, String> {
    let mut process = state.process.lock().map_err(|e| e.to_string())?;
    let child = process.0.as_mut().ok_or("Python sidecar stopped")?;
    match child.try_wait().map_err(|e| e.to_string())? {
        None => Ok(state.config.clone()),
        Some(status) => Err(format!("Python sidecar exited: {status}")),
    }
}

fn clean_win_path(p: PathBuf) -> PathBuf {
    let s = p.to_string_lossy();
    PathBuf::from(s.strip_prefix(r"\\?\").unwrap_or(&s))
}

fn backend_command() -> io::Result<Command> {
    let exe = env::current_exe()?;
    let dir = exe.parent().ok_or_else(|| io::Error::other("Missing executable directory"))?;
    for name in ["sidecar/opticslab-backend.exe", "opticslab-backend.exe"] {
        let path = dir.join(name);
        if path.is_file() {
            let mut command = Command::new(path);
            command.current_dir(dir);
            return Ok(command);
        }
    }
    let manifest = Path::new(env!("CARGO_MANIFEST_DIR"));
    let source = clean_win_path(manifest.join("../backend").canonicalize()?);
    let python = clean_win_path(env::var_os("OPTICSLAB_PYTHON").map(PathBuf::from).into_iter()
        .chain([manifest.join("../.venv/Scripts/python.exe"), manifest.join("../backend/.venv/Scripts/python.exe"), manifest.join("../../.venvs/opticslab/Scripts/python.exe")])
        .find(|p| p.is_file()).ok_or_else(|| io::Error::new(io::ErrorKind::NotFound, "Set OPTICSLAB_PYTHON to the opticslab interpreter"))?.canonicalize()?);
    let mut command = Command::new(python);
    command.current_dir(source).args(["-B", "-m", "src.backend.server"]);
    Ok(command)
}

fn start() -> io::Result<Backend> {
    let mut command = backend_command()?;
    let mut secret = [0u8; 32];
    OsRng.fill_bytes(&mut secret);
    let token: String = secret.iter().map(|byte| format!("{byte:02x}")).collect();
    command.args(["--host", "127.0.0.1", "--port", "0"])
        .env("OPTICSLAB_TOKEN", &token).env("QT_QPA_PLATFORM", "offscreen").stdin(Stdio::null()).stdout(Stdio::piped());
    #[cfg(windows)]
    { use std::os::windows::process::CommandExt; command.creation_flags(0x08000000); }
    let mut child = command.spawn()?;
    let stdout = child.stdout.take().expect("piped stdout");
    let process = Process(Some(child));
    let (sender, receiver) = mpsc::channel();
    thread::Builder::new().name("sidecar-output".into()).spawn(move || {
        let mut stream = BufReader::new(stdout);
        let mut line = String::new();
        let mut found = None;
        while let Ok(n) = stream.read_line(&mut line) {
            if n == 0 { break; }
            if let Some(p) = line.trim().strip_prefix("OPTICSLAB_BACKEND_READY ").and_then(|v| v.parse::<u16>().ok()).filter(|p| *p > 0) {
                found = Some(p);
                break;
            }
            line.clear();
        }
        let _ = sender.send(found);
        let _ = io::copy(&mut stream, &mut io::sink());
    })?;
    let port = receiver.recv_timeout(Duration::from_secs(45)).map_err(|e| io::Error::other(format!("Waiting for Python sidecar: {e}")))?
        .ok_or_else(|| io::Error::other("Python sidecar did not report a valid READY port"))?;
    Ok(Backend { config: BackendConfig { port, token }, process: Mutex::new(process) })
}

pub fn run() {
    tauri::Builder::default().setup(|app| { app.manage(start()?); Ok(()) })
        .invoke_handler(tauri::generate_handler![get_backend_config])
        .on_window_event(|window, event| {
            if window.label() == "main" && matches!(event, WindowEvent::Destroyed) {
                if let Some(state) = window.try_state::<Backend>() { state.stop(); }
            }
        })
        .build(tauri::generate_context!()).expect("Failed to start OpticsLab").run(|app,event| {
            if matches!(event, RunEvent::Exit) {
                if let Some(state) = app.try_state::<Backend>() { state.stop(); }
            }
        });
}
