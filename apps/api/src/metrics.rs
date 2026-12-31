// 로컬 D1 부하 시험에서만 등록한다.
use crate::{App, error::*, now};
use axum::{Json, extract::State};
use serde_json::{Value, json};
use std::{fs::read_to_string, sync::Arc};

pub async fn usage() -> Result<Json<Value>> {
    let read = |name: &str| read_to_string(format!("/sys/fs/cgroup/{name}")).map_err(|_| INTERNAL);
    let cpu = read("cpu.stat")?;
    let field = |key: &str| {
        cpu.lines()
            .filter_map(|s| s.split_once(' '))
            .find(|(k, _)| *k == key)
            .and_then(|(_, v)| v.parse::<u64>().ok())
            .ok_or(INTERNAL)
    };
    let seconds = field("usage_usec")? as f64 / 1e6;
    let mib = |name| {
        read(name)?
            .trim()
            .parse::<f64>()
            .map(|v| v / 1048576.0)
            .map_err(|_| INTERNAL)
    };
    let status = read_to_string("/proc/self/status").map_err(|_| INTERNAL)?;
    let value = |key: &str| {
        status
            .lines()
            .find_map(|s| s.strip_prefix(key))
            .map(str::trim)
            .ok_or(INTERNAL)
    };
    let rss = value("VmRSS:")?
        .split_whitespace()
        .next()
        .and_then(|s| s.parse::<f64>().ok())
        .ok_or(INTERNAL)?
        / 1024.0;
    let mut cpus = Vec::new();
    for part in value("Cpus_allowed_list:")?.split(',') {
        let (a, b) = part.split_once('-').unwrap_or((part, part));
        cpus.extend(
            a.parse::<u32>().map_err(|_| INTERNAL)?..=b.parse::<u32>().map_err(|_| INTERNAL)?,
        );
    }
    let max = read("cpu.max")?;
    let (quota, period) = max.trim().split_once(' ').ok_or(INTERNAL)?;
    let expected = |key| {
        std::env::var(key)
            .ok()
            .and_then(|s| s.parse::<f64>().ok())
            .ok_or(INTERNAL)
    };
    if quota.parse::<f64>().map_err(|_| INTERNAL)? / period.parse::<f64>().map_err(|_| INTERNAL)?
        != expected("LOAD_VCPU")?
        || mib("memory.max")? != expected("LOAD_MEMORY_MIB")?
    {
        return Err(INTERNAL);
    }
    Ok(Json(json!([seconds,mib("memory.peak")?,{
        "time":now(),"cpu_max":max.trim(),"cpus":cpus,
        "periods":field("nr_periods")?,"throttled":field("nr_throttled")?,"throttled_usec":field("throttled_usec")?,
        "memory_mib":mib("memory.current")?,"processes":{"rust":{"cpu_s":seconds,"rss_mib":rss}}
    }])))
}

pub async fn audit(State(app): State<Arc<App>>) -> Result<Json<Value>> {
    let rows = app
        .db
        .query(
            "SELECT (SELECT count(*) FROM rooms WHERE deleted_at IS NULL),
        (SELECT count(*) FROM room_members),
        (SELECT count(*) FROM game_matches WHERE end_reason='completed'),
        (SELECT count(*) FROM game_matches m,json_each(m.results) p WHERE m.end_reason='completed'
        AND json_array_length(m.results)=4 AND p.value ->> 'rank' IS NOT NULL)",
            json!([]),
        )
        .await?;
    let [rooms, members, matches, results] = rows.first().ok_or(INTERNAL)?.as_slice() else {
        return Err(INTERNAL);
    };
    Ok(Json(
        json!({"rooms":rooms,"members":members,"matches":matches,"results":results}),
    ))
}
