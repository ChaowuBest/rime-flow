//! Linux test layer for the route B segmenter. Not shipped: Weasel on Windows uses
//! `src/lua.rs`, which links the Lua API exported by rime.dll. Here librime-lua links the
//! system Lua 5.4 dynamically, so this library links the same shared object and gets the
//! same Lua state functions. The module name, closure and output match `src/lua.rs`.
use rime_mixed_input::{
    load_host_segmenter,
    segment::{lua_lines, Segmenter},
};
use std::{ffi::c_void, os::raw::c_int, path::Path};
type State = *mut c_void;
#[link(name = "lua5.4")]
extern "C" {
    fn lua_tolstring(l: State, index: c_int, len: *mut usize) -> *const u8;
    fn lua_pushlstring(l: State, s: *const u8, len: usize) -> *const u8;
    fn lua_pushcclosure(l: State, func: unsafe extern "C" fn(State) -> c_int, n: c_int);
    fn lua_newuserdatauv(l: State, len: usize, nuvalue: c_int) -> *mut c_void;
    fn luaL_testudata(l: State, idx: c_int, tname: *const u8) -> *mut c_void;
    fn luaL_newmetatable(l: State, tname: *const u8) -> c_int;
    fn lua_setfield(l: State, idx: c_int, k: *const u8);
    fn lua_setmetatable(l: State, idx: c_int) -> c_int;
}
const UPVALUE_ONE: c_int = -1_001_001; // lua_upvalueindex(1), stock Lua 5.4
const SPLIT_NAME: &[u8] = b"rime_mixed_split.v1\0";

unsafe fn arg(l: State, index: c_int) -> Option<String> {
    let mut n = 0;
    let ptr = lua_tolstring(l, index, &mut n);
    if ptr.is_null() || n > 4096 {
        return None;
    }
    std::str::from_utf8(std::slice::from_raw_parts(ptr, n))
        .ok()
        .map(str::to_owned)
}

unsafe extern "C" fn release_split(l: State) -> c_int {
    let slot = luaL_testudata(l, 1, SPLIT_NAME.as_ptr()).cast::<*mut Segmenter>();
    if !slot.is_null() {
        let ptr = slot.replace(std::ptr::null_mut());
        if !ptr.is_null() {
            drop(Box::from_raw(ptr));
        }
    }
    0
}

unsafe extern "C" fn split(l: State) -> c_int {
    let result = std::panic::catch_unwind(|| {
        let input = arg(l, 1)?;
        let slot = luaL_testudata(l, UPVALUE_ONE, SPLIT_NAME.as_ptr()).cast::<*mut Segmenter>();
        let out = lua_lines(&(*slot.as_ref()?).as_ref()?.splits(&input, 3));
        (!out.is_empty()).then_some(out)
    });
    if let Ok(Some(out)) = result {
        lua_pushlstring(l, out.as_ptr(), out.len());
        1
    } else {
        0
    }
}

#[no_mangle]
unsafe extern "C" fn luaopen_rime_mixed_split(l: State) -> c_int {
    let slot =
        lua_newuserdatauv(l, std::mem::size_of::<*mut Segmenter>(), 0).cast::<*mut Segmenter>();
    slot.write(std::ptr::null_mut());
    luaL_newmetatable(l, SPLIT_NAME.as_ptr());
    lua_pushcclosure(l, release_split, 0);
    lua_setfield(l, -2, c"__gc".as_ptr().cast());
    lua_setmetatable(l, -2);
    let loaded = std::panic::catch_unwind(|| {
        let dir = arg(l, 1)?;
        load_host_segmenter(Path::new(&dir)).ok().map(Box::new)
    });
    if let Ok(Some(seg)) = loaded {
        slot.write(Box::into_raw(seg));
        lua_pushcclosure(l, split, 1);
        1
    } else {
        0
    }
}
