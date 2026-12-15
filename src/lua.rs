//! Weasel 0.17.4 x64 exports its embedded Lua 5.4 API directly from rime.dll.
use super::segment::{Piece, Segmenter};
use super::Mixed;
use std::{ffi::c_void, os::raw::c_int, path::Path};
type State = *mut c_void;
#[link(name = "rime", kind = "raw-dylib")]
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
// The Lua module caches one closure per VM. Its typed upvalue owns the decoder.
// A process-global Rust static would leak the entire lexicon on DLL unload.
type Slot = *mut Mixed;
const NAME: &[u8] = b"rime_mixed_input.v1\0";
const UPVALUE_ONE: c_int = -1_001_001; // lua_upvalueindex(1), stock Lua 5.4
unsafe extern "C" fn release(l: State) -> c_int {
    let slot = luaL_testudata(l, 1, NAME.as_ptr()).cast::<Slot>();
    if !slot.is_null() {
        let ptr = slot.replace(std::ptr::null_mut());
        if !ptr.is_null() {
            drop(Box::from_raw(ptr));
        }
    }
    0
}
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
unsafe extern "C" fn query(l: State) -> c_int {
    let result = std::panic::catch_unwind(|| {
        let input = arg(l, 1)?;
        let slot = luaL_testudata(l, UPVALUE_ONE, NAME.as_ptr()).cast::<Slot>();
        (*slot.as_ref()?).as_ref()?.query(&input)
    });
    if let Ok(Some(out)) = result {
        lua_pushlstring(l, out.as_ptr(), out.len());
        1
    } else {
        0
    }
}
#[no_mangle]
unsafe extern "C" fn luaopen_rime_mixed_input(l: State) -> c_int {
    let slot = lua_newuserdatauv(l, std::mem::size_of::<Slot>(), 0).cast::<Slot>();
    slot.write(std::ptr::null_mut());
    luaL_newmetatable(l, NAME.as_ptr());
    lua_pushcclosure(l, release, 0);
    lua_setfield(l, -2, c"__gc".as_ptr().cast());
    lua_setmetatable(l, -2);
    let loaded = std::panic::catch_unwind(|| {
        let path = arg(l, 1)?;
        Mixed::load(Path::new(&path)).ok().map(Box::new)
    });
    if let Ok(Some(engine)) = loaded {
        slot.write(Box::into_raw(engine));
        lua_pushcclosure(l, query, 1);
        1
    } else {
        0
    }
}

// Route B prototype: one Segmenter per VM, owned by the closure's upvalue like `Mixed`.
const SPLIT_NAME: &[u8] = b"rime_mixed_split.v1\0";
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
        let s = (*slot.as_ref()?).as_ref()?.splits(&input, 3);
        let mut out = String::new();
        for s in &s {
            out += &format!("{:.3}	{:.3}", s.margin, s.english);
            for p in &s.pieces {
                match p {
                    Piece::Pinyin(a, b) => out += &format!("	P:{a}:{b}"),
                    Piece::English(w) => out += &format!("	E:{w}"),
                }
            }
            out.push('\n');
        }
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
        super::load_segmenter(Path::new(&dir), Default::default())
            .ok()
            .map(Box::new)
    });
    if let Ok(Some(seg)) = loaded {
        slot.write(Box::into_raw(seg));
        lua_pushcclosure(l, split, 1);
        1
    } else {
        0
    }
}
