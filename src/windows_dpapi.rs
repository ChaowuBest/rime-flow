//! Current-user DPAPI. The nonempty optional entropy separates application purposes.
use std::{ffi::c_void, io, ptr};

#[repr(C)]
struct Blob {
    len: u32,
    data: *mut u8,
}

impl Blob {
    fn input(bytes: &[u8]) -> io::Result<Self> {
        Ok(Self {
            len: bytes
                .len()
                .try_into()
                .map_err(|_| io::ErrorKind::InvalidInput)?,
            data: bytes.as_ptr().cast_mut(),
        })
    }
}

#[link(name = "crypt32")]
extern "system" {
    fn CryptProtectData(
        input: *const Blob,
        description: *const u16,
        entropy: *const Blob,
        reserved: *mut c_void,
        prompt: *mut c_void,
        flags: u32,
        output: *mut Blob,
    ) -> i32;
    fn CryptUnprotectData(
        input: *const Blob,
        description: *mut *mut u16,
        entropy: *const Blob,
        reserved: *mut c_void,
        prompt: *mut c_void,
        flags: u32,
        output: *mut Blob,
    ) -> i32;
}

#[link(name = "kernel32")]
extern "system" {
    fn LocalFree(memory: *mut c_void) -> *mut c_void;
}

pub(crate) fn protect(data: &[u8], purpose: &[u8]) -> io::Result<Vec<u8>> {
    crypt(data, purpose, false)
}

pub(crate) fn unprotect(data: &[u8], purpose: &[u8]) -> io::Result<Vec<u8>> {
    crypt(data, purpose, true)
}

fn crypt(data: &[u8], purpose: &[u8], decrypt: bool) -> io::Result<Vec<u8>> {
    const CRYPTPROTECT_UI_FORBIDDEN: u32 = 1;
    if purpose.is_empty() {
        return Err(io::ErrorKind::InvalidInput.into());
    }
    let input = Blob::input(data)?;
    let entropy = Blob::input(purpose)?;
    let mut output = Blob {
        len: 0,
        data: ptr::null_mut(),
    };
    // DPAPI borrows the two input slices for this call and allocates its result with LocalAlloc.
    unsafe {
        let ok = if decrypt {
            CryptUnprotectData(
                &input,
                ptr::null_mut(),
                &entropy,
                ptr::null_mut(),
                ptr::null_mut(),
                CRYPTPROTECT_UI_FORBIDDEN,
                &mut output,
            )
        } else {
            CryptProtectData(
                &input,
                ptr::null(),
                &entropy,
                ptr::null_mut(),
                ptr::null_mut(),
                CRYPTPROTECT_UI_FORBIDDEN,
                &mut output,
            )
        };
        if ok == 0 {
            return Err(io::Error::last_os_error());
        }
        let bytes = if output.len == 0 {
            Vec::new()
        } else {
            std::slice::from_raw_parts(output.data, output.len as usize).to_vec()
        };
        LocalFree(output.data.cast());
        Ok(bytes)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn protected_data_is_bound_to_its_purpose() {
        let data = b"synthetic voice view";
        let encrypted = protect(data, b"test/view").unwrap();
        assert!(!encrypted.windows(data.len()).any(|part| part == data));
        assert_eq!(unprotect(&encrypted, b"test/view").unwrap(), data);
        assert!(unprotect(&encrypted, b"test/other").is_err());
        assert!(unprotect(data, b"test/view").is_err());
        assert!(protect(data, b"").is_err());
        assert!(unprotect(&encrypted, b"").is_err());
    }
}
