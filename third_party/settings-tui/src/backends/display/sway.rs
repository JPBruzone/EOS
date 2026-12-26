use super::{
    apply_grayscale, apply_night_light, is_grayscale_active, is_night_light_active,
    read_system_brightness, write_system_brightness, DisplayBackend, Monitor,
};
use anyhow::{anyhow, bail, Context, Result};
use async_trait::async_trait;
use serde_json::Value;
use std::process::Command;

pub struct SwayDisplayBackend;

impl SwayDisplayBackend {
    pub fn new() -> Result<Self> {
        let result = Command::new("swaymsg")
            .args(["-t", "get_version"])
            .output()?;
        if !result.status.success() {
            bail!("Sway IPC is not available");
        }
        Ok(Self)
    }

    pub fn parse_outputs(json: &str) -> Result<Vec<Monitor>> {
        let outputs: Value = serde_json::from_str(json)?;
        let outputs = outputs
            .as_array()
            .context("Invalid Sway outputs response")?;
        Ok(outputs
            .iter()
            .enumerate()
            .filter_map(|(index, output)| {
                let name = output["name"].as_str()?.to_string();
                let active = output["active"].as_bool().unwrap_or(true);
                let current = output.get("current_mode").unwrap_or(&Value::Null);
                let width = current["width"].as_i64().unwrap_or(0) as i32;
                let height = current["height"].as_i64().unwrap_or(0) as i32;
                let refresh_rate = current["refresh"].as_f64().unwrap_or(60_000.0) / 1000.0;
                let supported_modes = output["modes"]
                    .as_array()
                    .map(|modes| {
                        modes
                            .iter()
                            .filter_map(|mode| {
                                Some(format!(
                                    "{}x{}@{:.2}",
                                    mode["width"].as_i64()?,
                                    mode["height"].as_i64()?,
                                    mode["refresh"].as_f64()? / 1000.0
                                ))
                            })
                            .collect()
                    })
                    .unwrap_or_default();
                Some(Monitor {
                    id: index as i64,
                    name,
                    description: format!(
                        "{} {}",
                        output["make"].as_str().unwrap_or(""),
                        output["model"].as_str().unwrap_or("")
                    )
                    .trim()
                    .to_string(),
                    width,
                    height,
                    refresh_rate,
                    scale: output["scale"].as_f64().unwrap_or(1.0),
                    active,
                    primary: index == 0,
                    supported_modes,
                    mirror_of: None,
                })
            })
            .collect())
    }

    fn output_command(name: &str, args: &[&str]) -> Result<()> {
        let response = Command::new("swaymsg")
            .args(["-t", "command", "--", "output", name])
            .args(args)
            .output()?;
        let replies: Value = serde_json::from_slice(&response.stdout)
            .context("Sway did not return a valid command response")?;
        if response.status.success()
            && replies.as_array().is_some_and(|replies| {
                !replies.is_empty() && replies.iter().all(|reply| reply["success"] == true)
            })
        {
            Ok(())
        } else {
            Err(anyhow!(
                "Sway rejected output change: {} {}",
                replies,
                String::from_utf8_lossy(&response.stderr).trim()
            ))
        }
    }
}

#[async_trait]
impl DisplayBackend for SwayDisplayBackend {
    async fn get_monitors(&self) -> Result<Vec<Monitor>> {
        let output = Command::new("swaymsg")
            .args(["-t", "get_outputs"])
            .output()?;
        if !output.status.success() {
            bail!("Unable to query Sway outputs");
        }
        Self::parse_outputs(&String::from_utf8_lossy(&output.stdout))
    }

    async fn set_scale(&self, name: &str, scale: f64) -> Result<()> {
        if !scale.is_finite() || !(0.5..=3.0).contains(&scale) {
            bail!("Display scale must be between 0.5 and 3.0");
        }
        Self::output_command(name, &["scale", &format!("{scale:.3}")])
    }

    async fn set_monitor_mode(
        &self,
        name: &str,
        mode: &str,
        mirror_target: Option<&str>,
    ) -> Result<()> {
        if mirror_target.is_some() {
            bail!("Sway does not support mirroring through this backend");
        }
        let action = if mode == "disable" || mode == "off" {
            "disable"
        } else {
            "enable"
        };
        Self::output_command(name, &[action])
    }

    async fn set_resolution(
        &self,
        name: &str,
        width: i32,
        height: i32,
        refresh: f64,
    ) -> Result<()> {
        Self::output_command(name, &["mode", &format!("{width}x{height}@{refresh:.3}Hz")])
    }

    async fn get_brightness(&self) -> Result<Option<u32>> {
        Ok(read_system_brightness())
    }
    async fn set_brightness(&self, percent: u32) -> Result<()> {
        write_system_brightness(percent)
    }
    async fn is_night_light_enabled(&self) -> Result<bool> {
        is_night_light_active()
    }
    async fn set_night_light_enabled(&self, enabled: bool, temperature: u32) -> Result<()> {
        apply_night_light(enabled, temperature)
    }
    async fn is_grayscale_enabled(&self) -> Result<Option<bool>> {
        is_grayscale_active()
    }
    async fn set_grayscale_enabled(&self, enabled: bool) -> Result<()> {
        apply_grayscale(enabled)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reads_scale_and_modes_from_sway_ipc() {
        let json = r#"[{"name":"eDP-1","make":"BOE","model":"Panel","active":true,
          "scale":1.25,"current_mode":{"width":1366,"height":768,"refresh":59994},
          "modes":[{"width":1366,"height":768,"refresh":59994}]}]"#;
        let monitors = SwayDisplayBackend::parse_outputs(json).unwrap();
        assert_eq!(monitors.len(), 1);
        assert_eq!(monitors[0].name, "eDP-1");
        assert_eq!(monitors[0].scale, 1.25);
        assert!((monitors[0].refresh_rate - 59.994).abs() < 0.001);
        assert_eq!(monitors[0].supported_modes, ["1366x768@59.99"]);
    }
}
