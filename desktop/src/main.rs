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
        .invoke_handler(tauri::generate_handler![personal_available, start_personal]);
    builder
        .run(tauri::generate_context!())
        .expect("Unable to start MemoryLens");
}
