use crate::document;
use crate::error::{Error, Result};
use serde_json::{json, Value};

pub const MAX_FOLDERS: usize = 2_000;

pub fn contains(parent: &str, path: &str) -> bool {
    path == parent
        || path
            .strip_prefix(parent)
            .is_some_and(|suffix| suffix.starts_with('/'))
}

pub fn validate_path(path: &str) -> Result<()> {
    document::validate_name(path)?;
    if path.is_empty()
        || path
            .split('/')
            .any(|part| part.trim().is_empty() || part == "." || part == "..")
    {
        return Err(Error::new(
            "invalid_folder",
            "Enter a folder path with a name for each level.",
        ));
    }
    Ok(())
}

pub fn include(folders: &mut Vec<String>, path: &str) -> Result<()> {
    include_under(folders, path, "")
}

pub fn include_under(folders: &mut Vec<String>, path: &str, root: &str) -> Result<()> {
    if path.is_empty() {
        return Ok(());
    }
    validate_path(path)?;
    if !root.is_empty() {
        validate_path(root)?;
        if !contains(root, path) {
            return Err(Error::new(
                "invalid_folder",
                "The folder is outside the selected root.",
            ));
        }
    }
    let mut added = Vec::new();
    for end in path
        .match_indices('/')
        .map(|(offset, _)| offset)
        .chain(std::iter::once(path.len()))
    {
        if end < root.len() {
            continue;
        }
        let parent = &path[..end];
        if !folders.iter().any(|folder| folder == parent) {
            added.push(parent.to_owned());
        }
    }
    if folders.len() + added.len() > MAX_FOLDERS {
        return Err(Error::new(
            "capacity",
            "A playbook exceeds the 2,000-folder limit.",
        ));
    }
    folders.extend(added);
    Ok(())
}

pub fn folders(document: &Value) -> Result<Vec<String>> {
    let mut folders = Vec::new();
    if let Some(raw) = document.pointer("/root/properties/Folders_0") {
        let raw = raw
            .as_array()
            .ok_or_else(|| Error::new("invalid_document", "Folders must be an array of paths."))?;
        if raw.len() > MAX_FOLDERS {
            return Err(Error::new(
                "capacity",
                "A playbook exceeds the 2,000-folder limit.",
            ));
        }
        for value in raw {
            let path = value
                .as_str()
                .ok_or_else(|| Error::new("invalid_document", "A folder path must be text."))?;
            validate_path(path)?;
            include(&mut folders, path)?;
        }
    }
    for play in document::normalized_plays(document)? {
        include(&mut folders, &play.folder)?;
    }
    Ok(folders)
}

pub fn replace(document: &mut Value, folders: &[String]) {
    document["root"]["properties"]["Folders_0"] = json!(folders);
}

pub fn merge(document: &mut Value, added: &[String]) -> Result<()> {
    let mut combined = folders(document)?;
    for path in added {
        include(&mut combined, path)?;
    }
    if !combined.is_empty() || document.pointer("/root/properties/Folders_0").is_some() {
        replace(document, &combined);
    }
    Ok(())
}

pub fn create(document: &mut Value, path: &str) -> Result<()> {
    validate_path(path)?;
    let mut values = folders(document)?;
    if values.iter().any(|value| value == path) {
        return Err(Error::new(
            "folder_exists",
            "A folder with that path already exists.",
        ));
    }
    include(&mut values, path)?;
    replace(document, &values);
    Ok(())
}

pub fn rename(document: &mut Value, source: &str, target: &str) -> Result<()> {
    validate_path(source)?;
    validate_path(target)?;
    let values = folders(document)?;
    require(&values, source)?;
    if source == target {
        return Ok(());
    }
    if contains(source, target) || values.iter().any(|value| contains(target, value)) {
        return Err(Error::new(
            "folder_exists",
            "Choose a new folder path outside the existing folder.",
        ));
    }
    let remap = |path: &str| {
        if contains(source, path) {
            format!("{target}{}", &path[source.len()..])
        } else {
            path.to_owned()
        }
    };
    let mut renamed = Vec::new();
    for path in &values {
        include(&mut renamed, &remap(path))?;
    }
    let mut plays = document::plays(document)?.clone();
    for play in &mut plays {
        let folder = document::play_from_raw(play)?.folder;
        if contains(source, &folder) {
            play["Folder_0"] = json!(remap(&folder));
        }
    }
    document::replace_plays(document, plays)?;
    replace(document, &renamed);
    Ok(())
}

pub fn delete(document: &mut Value, path: &str) -> Result<()> {
    let mut values = folders(document)?;
    require(&values, path)?;
    values.retain(|folder| !contains(path, folder));
    let parent = path.rsplit_once('/').map_or("", |(parent, _)| parent);
    let mut plays = document::plays(document)?.clone();
    for play in &mut plays {
        if contains(path, &document::play_from_raw(play)?.folder) {
            play["Folder_0"] = json!(parent);
        }
    }
    document::replace_plays(document, plays)?;
    replace(document, &values);
    Ok(())
}

pub fn require(folders: &[String], path: &str) -> Result<()> {
    if !folders.iter().any(|folder| folder == path) {
        return Err(Error::new(
            "invalid_folder",
            "This folder is no longer available.",
        ));
    }
    Ok(())
}
