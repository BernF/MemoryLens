#[path = "../src/service.rs"]
mod service;

#[test]
#[ignore = "requires a locally packaged service"]
fn desktop_owns_service_lifetime() {
    use std::io::{Read, Write};
    use std::net::TcpStream;
    let home = std::env::temp_dir().join(format!("personal-check-{}", std::process::id()));
    std::fs::create_dir(&home).unwrap();
    for var in ["HOME", "LOCALAPPDATA", "XDG_DATA_HOME"] {
        std::env::set_var(var, &home);
    }
    let package = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("dist/personal");
    let mut child = service::Service::start(&package).unwrap();
    assert!(child.running());
    #[cfg(feature = "personal")]
    {
        let status = child
            .request(serde_json::json!({"action":"status"}))
            .unwrap();
        assert_eq!(status["folders"], serde_json::json!([]));
    }
    let address = format!("127.0.0.1:{}", child.port);
    let mut stream = TcpStream::connect(&address).unwrap();
    stream
        .set_read_timeout(Some(std::time::Duration::from_secs(5)))
        .unwrap();
    write!(
        stream,
        "GET /desktop/status HTTP/1.0\r\nHost: {address}\r\n\r\n"
    )
    .unwrap();
    let mut response = String::new();
    stream.read_to_string(&mut response).unwrap();
    assert!(response.contains(&child.identity));
    drop(child);
    assert!(TcpStream::connect(address).is_err());
    std::fs::remove_dir_all(home).unwrap();
}
