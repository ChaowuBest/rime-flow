//! `%APPDATA%\rime-flow\voice.ini`: `Name=Value` lines, `#` starts a comment. Every entry is
//! optional. Changes apply when the program starts again.
use std::path::PathBuf;

pub const TEMPLATE: &str = "\
# 行云语音（Windows）设置。改完后从托盘退出，再重新启动 rime-flow-voice-win.exe。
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
    fn mistakes_are_reported() {
        assert!(parse("TriggerKey=F25", defaults()).is_err());
        assert!(parse("Trigger=RAlt", defaults()).is_err());
        assert!(parse("RAlt", defaults()).is_err());
    }
}
