#![cfg_attr(target_os = "windows", windows_subsystem = "windows")]

#[cfg(feature = "personal")]
mod service;

#[cfg(feature = "personal")]
#[tauri::command]
async fn start_personal(
    state: tauri::State<'_, std::sync::Mutex<Option<service::Service>>>,
) -> Result<(u16, String), String> {
    let mut slot = state.lock().map_err(|_| "Personal service unavailable")?;
    if slot.as_mut().is_some_and(|child| !child.running()) {
        *slot = None;
    }
    if slot.is_none() {
        // The Python DLL needs this before the service can report errors.
        // Shared-library connections never start the local service.
        #[cfg(windows)]
        if let Some(root) = std::env::var_os("SystemRoot") {
            let runtime = std::path::PathBuf::from(root).join("System32/VCRUNTIME140.dll");
            if !runtime.is_file() {
                return Err("missing-vc-runtime".into());
            }
        }
        let exe = std::env::current_exe().map_err(|_| "Cannot locate application")?;
        let directory = exe
            .parent()
            .ok_or("Missing application folder")?
            .join("personal");
        *slot = Some(service::Service::start(&directory).map_err(|_| {
            "Cannot open the personal library. Check the installation and storage."
        })?);
    }
    let child = slot.as_ref().unwrap();
    Ok((child.port, child.identity.clone()))
}

#[cfg(feature = "personal")]
#[tauri::command]
async fn folders(
    state: tauri::State<'_, std::sync::Mutex<Option<service::Service>>>,
    action: String,
    key: Option<String>,
    exclude: Option<Vec<String>>,
) -> Result<serde_json::Value, String> {
    let data = match action.as_str() {
        "select" | "films" | "copies" => {
            let Some(folder) = rfd::AsyncFileDialog::new().pick_folder().await else {
                return Ok(serde_json::Value::Null);
            };
            serde_json::json!({"action": action, "path": folder.path().to_str().ok_or("Unsupported folder name")?})
        }
        "networks" | "shareViewer" | "shareEditor" | "stopSharing" | "mode" | "preview"
        | "import" | "status" | "convert" | "skip" | "components" | "install" | "analyze" | "models" | "pause" => {
            serde_json::json!({"action":action, "key":key, "exclude":exclude})
        }
        _ => return Err("Unknown folder action".into()),
    };
    state
        .lock()
        .map_err(|_| "Service unavailable")?
        .as_mut()
        .ok_or("Open a personal library first")?
        .request(data)
}

#[tauri::command]
fn personal_available() -> bool {
    cfg!(feature = "personal")
}

fn main() {
    let builder = tauri::Builder::default();
    #[cfg(not(feature = "personal"))]
    let builder = builder.invoke_handler(tauri::generate_handler![personal_available]);
    #[cfg(feature = "personal")]
    let builder = builder
        .manage(std::sync::Mutex::new(None::<service::Service>))
        .invoke_handler(tauri::generate_handler![
            personal_available,
            start_personal,
            folders
        ]);
    builder
        .run(tauri::generate_context!())
        .expect("Unable to start MemoryLens");
}
