//! A microsecond clock for Lua inside Weasel's rime.dll, used only by eval/perf_probe.lua.
//! Lua's os.clock has millisecond resolution on Windows, too coarse for one Rime query.
#![cfg(windows)]
use std::{ffi::c_void, os::raw::c_int, sync::OnceLock, time::Instant};
type State = *mut c_void;
#[link(name = "rime", kind = "raw-dylib")]
extern "C" {
    fn lua_pushnumber(l: State, n: f64);
    fn lua_pushcclosure(l: State, func: unsafe extern "C" fn(State) -> c_int, n: c_int);
}
static START: OnceLock<Instant> = OnceLock::new();
unsafe extern "C" fn now(l: State) -> c_int {
    lua_pushnumber(l, START.get_or_init(Instant::now).elapsed().as_secs_f64() * 1e6);
    1
}
#[no_mangle]
unsafe extern "C" fn luaopen_perf_clock(l: State) -> c_int {
    START.get_or_init(Instant::now);
    lua_pushcclosure(l, now, 0);
    1
}
