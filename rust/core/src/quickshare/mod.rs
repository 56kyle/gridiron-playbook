mod blocks;
mod wire;

use crate::document::{self, Play};
use crate::error::{Error, Result};
use serde::{Deserialize, Serialize};
use serde_json::json;

pub const MAX_SHARE_BYTES: usize = 16 * 1024 * 1024;
pub const MAX_PLAYS: usize = 2000;
pub const MAX_ROUTES_PER_PLAY: usize = 256;
pub const MAX_POINTS_PER_PLAY: usize = 16384;
pub const MAX_TOTAL_POINTS: usize = 200000;
pub const MAX_NAME_LENGTH: usize = 1024;
const MAX_FIELD_COORDINATE: f64 = f64::MAX / (4 * MAX_POINTS_PER_PLAY) as f64;

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum ShareKind {
    Play,
    Playbook,
    Folder,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Precision {
    Exact,
    Millimeter,
    Centimeter,
}

impl Precision {
    pub fn parse(value: &str) -> Result<Self> {
        match value {
            "exact" => Ok(Self::Exact),
            "1mm" => Ok(Self::Millimeter),
            "1cm" => Ok(Self::Centimeter),
            _ => Err(invalid("Unknown Quickshare precision.")),
        }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
#[serde(deny_unknown_fields)]
pub struct Snapshot {
    pub version: u8,
    pub kind: ShareKind,
    pub plays: Vec<Play>,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub folders: Vec<String>,
    #[serde(default, skip_serializing_if = "String::is_empty")]
    pub folder: String,
}

pub(super) fn invalid(message: impl Into<String>) -> Error {
    Error::new("invalid_share", message)
}

pub(super) fn too_large() -> Error {
    Error::new("share_too_large", "The Quickshare size limit is 16 MiB.")
}

pub(super) fn validate_name(name: &str) -> Result<()> {
    if name.chars().count() > MAX_NAME_LENGTH || name.contains('\0') {
        return Err(invalid(
            "Quickshare names must be valid text of at most 1024 characters without NUL.",
        ));
    }
    Ok(())
}

pub(super) fn folder_table(snapshot: &Snapshot) -> Result<Vec<String>> {
    let mut folders = Vec::new();
    for path in snapshot
        .folders
        .iter()
        .chain(snapshot.plays.iter().map(|play| &play.folder))
    {
        crate::folder::include_under(&mut folders, path, &snapshot.folder)
            .map_err(|error| invalid(error.message))?;
    }
    Ok(folders)
}

pub fn validate_snapshot(snapshot: &Snapshot) -> Result<()> {
    if snapshot.version != 1
        || (snapshot.plays.is_empty() && snapshot.kind != ShareKind::Folder)
        || snapshot.plays.len() > MAX_PLAYS
        || (snapshot.kind == ShareKind::Play && snapshot.plays.len() != 1)
    {
        return Err(invalid("Invalid Quickshare version or play count."));
    }
    if snapshot.folders.len() > crate::folder::MAX_FOLDERS {
        return Err(invalid("The Quickshare folder limit is 2,000."));
    }
    let mut seen = std::collections::HashSet::new();
    for path in &snapshot.folders {
        crate::folder::validate_path(path).map_err(|error| invalid(error.message))?;
        if !seen.insert(path) {
            return Err(invalid("A folder appears more than once."));
        }
    }
    if snapshot.kind == ShareKind::Folder {
        if snapshot.folder.is_empty()
            || !snapshot.folders.contains(&snapshot.folder)
            || snapshot
                .folders
                .iter()
                .any(|path| !crate::folder::contains(&snapshot.folder, path))
            || snapshot
                .plays
                .iter()
                .any(|play| !crate::folder::contains(&snapshot.folder, &play.folder))
        {
            return Err(invalid(
                "A folder share must contain only its declared folder and descendants.",
            ));
        }
    } else if !snapshot.folder.is_empty() {
        return Err(invalid("Only a folder share can declare a root folder."));
    }
    folder_table(snapshot)?;
    let mut total = 0;
    for play in &snapshot.plays {
        validate_name(&play.play_name)?;
        validate_name(&play.formation_name)?;
        if !play.folder.is_empty() {
            crate::folder::validate_path(&play.folder).map_err(|error| invalid(error.message))?;
        }
        if play.routes.len() > MAX_ROUTES_PER_PLAY {
            return Err(invalid("A play exceeds the Quickshare route limit."));
        }
        let count: usize = play.routes.iter().map(|route| route.points.len()).sum();
        if count > MAX_POINTS_PER_PLAY {
            return Err(invalid("A play exceeds the Quickshare waypoint limit."));
        }
        total += count;
        if total > MAX_TOTAL_POINTS {
            return Err(invalid(
                "This playbook exceeds the Quickshare waypoint limit.",
            ));
        }
        for point in play.routes.iter().flat_map(|route| &route.points) {
            if !(point.x.abs() <= MAX_FIELD_COORDINATE
                && point.y.abs() <= MAX_FIELD_COORDINATE
                && point.z.is_finite())
            {
                return Err(invalid(
                    "Quickshare coordinates must be finite and fit the field diagram.",
                ));
            }
        }
    }
    Ok(())
}

pub fn encode_snapshot(snapshot: &Snapshot, precision: Precision) -> Result<Vec<u8>> {
    validate_snapshot(snapshot)?;
    wire::encode(snapshot, precision)
}

pub fn decode_share(data: &[u8]) -> Result<Snapshot> {
    let snapshot = wire::decode(data)?;
    validate_snapshot(&snapshot)?;
    Ok(snapshot)
}

pub fn encode_share(
    document: &str,
    indices: &[usize],
    kind: &str,
    precision: &str,
) -> Result<Vec<u8>> {
    let raw = document::parse_document(document)?;
    let available = document::normalized_plays(&raw)?;
    let kind = match kind {
        "play" => ShareKind::Play,
        "playbook" => ShareKind::Playbook,
        _ => return Err(invalid("Unknown Quickshare selection.")),
    };
    let mut selected = indices.to_vec();
    selected.sort_unstable();
    if selected.windows(2).any(|pair| pair[0] == pair[1]) {
        return Err(invalid("Select each play only once."));
    }
    let plays: Vec<Play> = selected
        .iter()
        .map(|&index| {
            available
                .get(index)
                .cloned()
                .ok_or_else(|| invalid("A selected play is no longer available."))
        })
        .collect::<Result<Vec<_>>>()?;
    let mut folders = if kind == ShareKind::Playbook {
        crate::folder::folders(&raw)?
    } else {
        Vec::new()
    };
    for play in &plays {
        crate::folder::include(&mut folders, &play.folder)?;
    }
    encode_snapshot(
        &Snapshot {
            version: 1,
            kind,
            plays,
            folders,
            folder: String::new(),
        },
        Precision::parse(precision)?,
    )
}

pub fn encode_folder_share(document: &str, folder: &str, precision: &str) -> Result<Vec<u8>> {
    let raw = document::parse_document(document)?;
    let all = crate::folder::folders(&raw)?;
    crate::folder::require(&all, folder)?;
    let folders = all
        .into_iter()
        .filter(|path| crate::folder::contains(folder, path))
        .collect();
    let plays = document::normalized_plays(&raw)?
        .into_iter()
        .filter(|play| crate::folder::contains(folder, &play.folder))
        .collect();
    encode_snapshot(
        &Snapshot {
            version: 1,
            kind: ShareKind::Folder,
            plays,
            folders,
            folder: folder.to_owned(),
        },
        Precision::parse(precision)?,
    )
}

pub fn inspect_share(data: &[u8]) -> Result<String> {
    let snapshot = decode_share(data)?;
    let plays = snapshot.plays.iter().map(|play| {
        let routes = play.routes.iter().map(|route| json!({
            "slot": route.slot,
            "points": route.points,
            "yards": crate::block::route_yards_without_blocks(route, crate::formation::start(&play.formation_name, route.slot)),
            "ends_with_block": crate::block::ends_with_block(&route.points),
        })).collect::<Vec<_>>();
        json!({"formation_name": play.formation_name, "play_name": play.play_name, "routes": routes,"folder":play.folder,"is_best":play.is_best})
    }).collect::<Vec<_>>();
    serde_json::to_string(
        &json!({"version": snapshot.version, "kind": snapshot.kind, "plays": plays,"folders":snapshot.folders,"folder":snapshot.folder}),
    )
    .map_err(|error| invalid(error.to_string()))
}

pub fn import_share(template: &str, data: &[u8]) -> Result<String> {
    let snapshot = decode_share(data)?;
    let mut target = document::parse_document(template)?;
    let mut imported = snapshot
        .plays
        .iter()
        .map(document::play_to_raw)
        .collect::<Vec<_>>();
    if snapshot.kind != ShareKind::Playbook {
        imported.extend(document::plays(&target)?.iter().cloned());
    } else {
        crate::folder::replace(&mut target, &snapshot.folders);
    }
    document::replace_plays(&mut target, imported)?;
    crate::folder::merge(&mut target, &snapshot.folders)?;
    let encoded = document::serialize_document(&target)?;
    serde_json::to_string(&json!({"kind": snapshot.kind, "document": encoded}))
        .map_err(|error| invalid(error.to_string()))
}
