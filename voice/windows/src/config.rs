//! `%APPDATA%\rime-flow\voice.ini`: `Name=Value` lines, `#` starts a comment. Every entry is
//! optional. Changes apply when the program starts again.
use std::path::PathBuf;

pub const TEMPLATE: &str = "\
# 行云语音（Windows）设置。改完后从托盘退出，再重新启动 rime-flow-voice-win.exe。
# 也可以在托盘菜单中即时启用或停用语音。
Enabled=True
# 按住说话的键：RAlt、RCtrl、RShift、CapsLock、ScrollLock、Pause、F1 到 F24，或十六进制虚拟键码如 0xA5。
TriggerKey=RAlt
# 语音核心程序，留空用本程序旁边的 rime-flow-voice.exe。
Core=
# 模型目录，留空用 %LOCALAPPDATA%\\rime-flow\\voice-model。
Model=
# Rime 用户目录，留空用 %APPDATA%\\Rime。词表是其中的 mixed-input\\terms.tsv。
Rime=
# 保存录音和识别结果的目录，留空不保存。
Recordings=
";

#[derive(Debug, PartialEq)]
pub struct Config {
    pub enabled: bool,
    pub trigger: u16,
    pub trigger_name: String,
    pub core: PathBuf,
    pub model: PathBuf,
    pub rime: PathBuf,
    pub recordings: Option<PathBuf>,
}

/// Defaults come from the caller so the parser stays free of the environment.
pub struct Defaults {
    pub core: PathBuf,
    pub model: PathBuf,
    pub rime: PathBuf,
}

pub fn parse(text: &str, defaults: Defaults) -> Result<Config, String> {
    let mut config = Config {
        enabled: true,
        trigger: 0xA5, // VK_RMENU
        trigger_name: "RAlt".into(),
        core: defaults.core,
        model: defaults.model,
        rime: defaults.rime,
        recordings: None,
    };
    for (n, line) in text.lines().enumerate() {
        let line = line.trim().trim_start_matches('\u{feff}');
        if line.is_empty() || line.starts_with('#') {
            continue;
        }
        let Some((name, value)) = line.split_once('=') else {
            return Err(format!("voice.ini 第 {} 行缺少 =", n + 1));
        };
        let value = value.trim();
        if value.is_empty() {
            continue;
        }
        match name.trim() {
            "Enabled" => {
                let value = value.split('#').next().unwrap().trim();
                config.enabled = match value {
                    v if v.eq_ignore_ascii_case("true") => true,
                    v if v.eq_ignore_ascii_case("false") => false,
                    _ => return Err("voice.ini: Enabled 应为 True 或 False".into()),
                };
            }
            "TriggerKey" => {
                config.trigger =
                    key_code(value).ok_or_else(|| format!("voice.ini: 不认识的按键 {value}"))?;
                config.trigger_name = value.into();
            }
            "Core" => config.core = value.into(),
            "Model" => config.model = value.into(),
            "Rime" => config.rime = value.into(),
            "Recordings" => config.recordings = Some(value.into()),
            other => return Err(format!("voice.ini: 未知设置 {other}")),
        }
    }
    Ok(config)
}

fn with_enabled(text: &str, enabled: bool) -> String {
    let value = if enabled { "True" } else { "False" };
    let mut result = String::new();
    let mut found = false;
    for line in text.split_inclusive('\n') {
        if let Some((name, rest)) = line.split_once('=') {
            if name.trim_start_matches('\u{feff}').trim() == "Enabled" {
                found = true;
                let old = rest.split('#').next().unwrap().trim();
                let start = name.len() + 1 + rest.find(old).unwrap();
                result.push_str(&line[..start]);
                result.push_str(value);
                result.push_str(&line[start + old.len()..]);
                continue;
            }
        }
        result.push_str(line);
    }
    if !found {
        let newline = if text.contains("\r\n") { "\r\n" } else { "\n" };
        if !text.is_empty() && !text.ends_with('\n') {
            result.push_str(newline);
        }
        result.push_str("Enabled=");
        result.push_str(value);
        result.push_str(newline);
    }
    result
}

#[cfg(windows)]
pub fn save_enabled(path: &std::path::Path, enabled: bool) -> std::io::Result<()> {
    use std::fs;
    use std::io::Write;
    let text = fs::read_to_string(path)?;
    let temp = path.with_extension(format!("ini.{}.tmp", std::process::id()));
    let mut file = fs::File::create_new(&temp)?;
    let written = file.write_all(with_enabled(&text, enabled).as_bytes());
    drop(file);
    written
        .and_then(|()| fs::rename(&temp, path))
        .inspect_err(|_| {
            let _ = fs::remove_file(temp);
        })
}

/// Keys that do nothing on their own in ordinary applications.
fn key_code(name: &str) -> Option<u16> {
    let code = match name.to_ascii_lowercase().as_str() {
        "ralt" => 0xA5,
        "rctrl" => 0xA3,
        "rshift" => 0xA1,
        "capslock" => 0x14,
        "scrolllock" => 0x91,
        "pause" => 0x13,
        lower => {
            if let Some(hex) = lower.strip_prefix("0x") {
                return u16::from_str_radix(hex, 16)
                    .ok()
                    .filter(|c| (1..=0xFE).contains(c));
            }
            let n: u16 = lower.strip_prefix('f')?.parse().ok()?;
            return (1..=24).contains(&n).then_some(0x6F + n); // VK_F1 is 0x70
        }
    };
    Some(code)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn defaults() -> Defaults {
        Defaults {
            core: "core.exe".into(),
            model: "model".into(),
            rime: "rime".into(),
        }
    }

    #[test]
    fn template_gives_the_defaults() {
        let config = parse(TEMPLATE, defaults()).unwrap();
        assert_eq!(
            (config.trigger, config.core, config.recordings),
            (0xA5, "core.exe".into(), None)
        );
    }

    #[test]
    fn keys_and_paths_are_read() {
        let config = parse(
            "TriggerKey=F13\nRime=D:\\Rime\nRecordings = D:\\rec\n",
            defaults(),
        )
        .unwrap();
        assert_eq!(config.trigger, 0x7C);
        assert_eq!(config.rime, PathBuf::from("D:\\Rime"));
        assert_eq!(config.recordings, Some("D:\\rec".into()));
        assert_eq!(parse("TriggerKey=0xA3", defaults()).unwrap().trigger, 0xA3);
    }

    #[test]
    fn toggling_preserves_existing_settings_and_comments() {
        let old = "# Enabled=False\r\nTriggerKey=F13";
        assert!(parse(old, defaults()).unwrap().enabled);
        let off = with_enabled(old, false);
        assert_eq!(off, format!("{old}\r\nEnabled=False\r\n"));
        assert!(!parse(&off, defaults()).unwrap().enabled);
        let edited = "\u{feff}Enabled = False  # keep\r\nCore=custom.exe\r\nEnabled=False";
        let on = with_enabled(edited, true);
        assert_eq!(on, edited.replace("False", "True"));
        assert!(parse(&on, defaults()).unwrap().enabled);
        assert!(parse("Enabled=maybe", defaults()).is_err());
    }

    #[cfg(windows)]
    #[test]
    fn disabling_and_reenabling_survives_reloading_the_settings_file() {
        let dir = std::env::temp_dir().join(format!("rfv-config-{}", std::process::id()));
        std::fs::create_dir(&dir).unwrap();
        let path = dir.join("voice.ini");
        let settings = "# custom trigger\r\nTriggerKey=F13\r\n";
        std::fs::write(&path, settings).unwrap();
        for enabled in [false, true] {
            save_enabled(&path, enabled).unwrap();
            let saved = std::fs::read_to_string(&path).unwrap();
            assert!(saved.starts_with(settings));
            assert_eq!(parse(&saved, defaults()).unwrap().enabled, enabled);
        }
        std::fs::remove_file(path).unwrap();
        std::fs::remove_dir(dir).unwrap();
    }

    #[test]
    fn mistakes_are_reported() {
        assert!(parse("TriggerKey=F25", defaults()).is_err());
        assert!(parse("Trigger=RAlt", defaults()).is_err());
        assert!(parse("RAlt", defaults()).is_err());
    }
}
