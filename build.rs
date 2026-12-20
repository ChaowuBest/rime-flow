fn main() {
    println!("cargo:rerun-if-env-changed=MIXED_LUA54_LIB");
    if let Ok(path) = std::env::var("MIXED_LUA54_LIB") {
        println!("cargo:rustc-link-search=native={path}");
        println!("cargo:rustc-link-lib=static=lua54");
    }
    if std::env::var("CARGO_CFG_TARGET_OS").as_deref() == Ok("android") {
        println!("cargo:rustc-link-arg=-Wl,-z,max-page-size=16384");
    }
}
