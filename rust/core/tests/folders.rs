use flate2::{write::ZlibEncoder, Compression};
use gridiron_playbook_core as core;
use serde_json::{json, Value};
use std::io::Write;

fn fixture() -> &'static str {
    include_str!("fixtures/folders.json")
}
fn edit(document: &str, command: Value) -> String {
    core::apply_edit(document, &command.to_string()).unwrap()
}
fn view(document: &str) -> Value {
    serde_json::from_str(&core::inspect_document(document).unwrap()).unwrap()
}

#[test]
fn folders_and_best_flags_survive_unreal_save_roundtrip() {
    let save = core::encode_save(fixture()).unwrap();
    let restored = core::decode_save(&save).unwrap();
    assert_eq!(view(&restored), view(fixture()));
    assert_eq!(core::encode_save(&restored).unwrap(), save);
}

#[test]
fn legacy_saves_gain_folder_descriptors_at_export() {
    let legacy = include_str!("../../../data/GridIronCustomPlays.json");
    let created = edit(legacy, json!({"type":"create_folder","folder":"New/Sub"}));
    let assigned = edit(
        &created,
        json!({"type":"assign_folder","indices":[0],"folder":"New/Sub"}),
    );
    let marked = edit(
        &assigned,
        json!({"type":"set_best_play","play_index":0,"is_best":true}),
    );
    let decoded = core::decode_save(&core::encode_save(&marked).unwrap()).unwrap();
    assert_eq!(view(&decoded)["plays"][0]["folder"], "New/Sub");
    assert_eq!(view(&decoded)["plays"][0]["is_best"], true);
    let raw: Value = serde_json::from_str(&decoded).unwrap();
    assert!(raw["schemas"]["schemas"].get("Folders").is_some());
    assert!(raw["schemas"]["schemas"]
        .get("CustomPlays.Folder")
        .is_some());
}

#[test]
fn export_registers_folders_referenced_by_imported_plays() {
    let mut raw: Value = serde_json::from_str(fixture()).unwrap();
    raw["root"]["properties"]["CustomPlays_0"][0]["Folder_0"] = json!("Imported/Nested");
    let restored = core::decode_save(&core::encode_save(&raw.to_string()).unwrap()).unwrap();
    let restored: Value = serde_json::from_str(&restored).unwrap();
    assert_eq!(
        restored["root"]["properties"]["Folders_0"],
        json!([
            "Free Safety Deep",
            "Free Safety Deep/example",
            "Empty",
            "Imported",
            "Imported/Nested"
        ])
    );
}

#[test]
fn rename_moves_descendants_and_delete_keeps_every_play() {
    let renamed = edit(
        fixture(),
        json!({"type":"rename_folder","folder":"Free Safety Deep","new_folder":"Coverage/Deep"}),
    );
    let renamed_view = view(&renamed);
    assert_eq!(renamed_view["plays"][0]["folder"], "Coverage/Deep");
    assert_eq!(renamed_view["plays"][1]["folder"], "Coverage/Deep/example");
    assert_eq!(renamed_view["plays"][2]["folder"], "");
    let deleted = edit(
        &renamed,
        json!({"type":"delete_folder","folder":"Coverage/Deep"}),
    );
    let deleted_view = view(&deleted);
    assert_eq!(deleted_view["folders"], json!(["Coverage", "Empty"]));
    assert_eq!(deleted_view["plays"][0]["folder"], "Coverage");
    assert_eq!(deleted_view["plays"][1]["folder"], "Coverage");
    assert_eq!(deleted_view["plays"].as_array().unwrap().len(), 3);
    assert_eq!(
        deleted_view["plays"][0]["routes"],
        view(fixture())["plays"][0]["routes"]
    );
}

#[test]
fn folder_operations_validate_paths_indices_and_collisions() {
    for command in [
        json!({"type":"create_folder","folder":"Free Safety Deep"}),
        json!({"type":"create_folder","folder":"a//b"}),
        json!({"type":"create_folder","folder":"../b"}),
        json!({"type":"rename_folder","folder":"Free Safety Deep","new_folder":"Empty"}),
        json!({"type":"rename_folder","folder":"Free Safety Deep","new_folder":"Free Safety Deep/nested"}),
        json!({"type":"delete_folder","folder":"missing"}),
        json!({"type":"assign_folder","indices":[99],"folder":"Empty"}),
        json!({"type":"assign_folder","indices":[0],"folder":"missing"}),
    ] {
        assert!(
            core::apply_edit(fixture(), &command.to_string()).is_err(),
            "{command}"
        );
    }
}

#[test]
fn creation_duplication_and_transfers_keep_organization() {
    let created = edit(
        fixture(),
        json!({"type":"create_play","formation_name":"Twins Left","play_name":"New","folder":"Empty"}),
    );
    assert_eq!(view(&created)["plays"][0]["folder"], "Empty");
    let copied = edit(
        fixture(),
        json!({"type":"duplicate_play","play_index":0,"play_name":"Copy"}),
    );
    assert_eq!(view(&copied)["plays"][0]["is_best"], true);
    let target = core::new_document().unwrap();
    let result: Value = serde_json::from_str(
        &core::transfer_plays(fixture(), &target, "[0,1,2]", 0, "move").unwrap(),
    )
    .unwrap();
    let imported = view(result["target"].as_str().unwrap());
    assert_eq!(imported, view(fixture()));
    assert!(view(result["source"].as_str().unwrap())["plays"]
        .as_array()
        .unwrap()
        .is_empty());
}

#[test]
fn sharing_a_folder_keeps_its_subtree_and_excludes_other_plays() {
    for precision in ["exact", "1mm", "1cm"] {
        let bytes = core::quickshare::encode_folder_share(fixture(), "Free Safety Deep", precision)
            .unwrap();
        let decoded = core::quickshare::decode_share(&bytes).unwrap();
        assert_eq!(decoded.kind, core::quickshare::ShareKind::Folder);
        assert_eq!(decoded.folder, "Free Safety Deep");
        assert_eq!(decoded.plays.len(), 2);
        assert!(decoded.plays[0].is_best);
        assert_eq!(
            decoded.folders,
            ["Free Safety Deep", "Free Safety Deep/example"]
        );
        let imported: Value =
            serde_json::from_str(&core::quickshare::import_share(fixture(), &bytes).unwrap())
                .unwrap();
        let imported = view(imported["document"].as_str().unwrap());
        assert_eq!(imported["plays"].as_array().unwrap().len(), 5);
        assert_eq!(imported["folders"], view(fixture())["folders"]);
        assert_eq!(imported["plays"][0], view(fixture())["plays"][0]);
    }
}

#[test]
fn empty_and_nested_folder_shares_are_valid_without_outside_ancestors() {
    for folder in ["Empty", "Free Safety Deep/example"] {
        let bytes = core::quickshare::encode_folder_share(fixture(), folder, "exact").unwrap();
        let decoded = core::quickshare::decode_share(&bytes).unwrap();
        assert_eq!(decoded.folders, [folder]);
        assert_eq!(decoded.plays.len(), usize::from(folder != "Empty"));
        let imported: Value = serde_json::from_str(
            &core::quickshare::import_share(&core::new_document().unwrap(), &bytes).unwrap(),
        )
        .unwrap();
        let imported = imported["document"].as_str().unwrap();
        core::decode_save(&core::encode_save(imported).unwrap()).unwrap();
        assert!(view(imported)["folders"]
            .as_array()
            .unwrap()
            .contains(&json!(folder)));
    }
}

#[test]
fn whole_book_shares_preserve_empty_folders_and_support_large_books() {
    let mut raw: Value = serde_json::from_str(fixture()).unwrap();
    let play = raw["root"]["properties"]["CustomPlays_0"][0].clone();
    raw["root"]["properties"]["CustomPlays_0"] = json!(vec![play; 150]);
    let bytes = core::quickshare::encode_share(
        &raw.to_string(),
        &(0..150).collect::<Vec<_>>(),
        "playbook",
        "1cm",
    )
    .unwrap();
    let decoded = core::quickshare::decode_share(&bytes).unwrap();
    assert_eq!(decoded.plays.len(), 150);
    assert!(decoded.folders.contains(&"Empty".to_owned()));
    assert!(decoded.plays.iter().all(|play| play.is_best));
}

fn compress(raw: &[u8]) -> Vec<u8> {
    let mut encoder = ZlibEncoder::new(Vec::new(), Compression::best());
    encoder.write_all(raw).unwrap();
    encoder.finish().unwrap()
}

#[test]
fn malformed_v3_metadata_is_rejected() {
    for raw in [
        b"GQS\x03\x02\x00\x02\x01A\x01A\x01\x00".as_slice(),
        b"GQS\x03\x02\x00\x01\x01A\x02\x00",
        b"GQS\x03\x02\x00\x01\x01A\x00\x00",
        b"GQS\x03\x00\x01\x01F\x00\x00\x01\x00\x01P\x00\x02\x00",
        b"GQS\x03\x00\x01\x01F\x00\x00\x01\x00\x01P\x01\x00\x00",
    ] {
        assert!(core::quickshare::decode_share(&compress(raw)).is_err());
    }
}

#[test]
fn sparse_share_tables_infer_ancestors_without_leaving_the_shared_root() {
    let mut snapshot: core::quickshare::Snapshot = serde_json::from_value(json!({
        "version":1,"kind":"playbook","folders":["A/B"],
        "plays":[{"formation_name":"Twins Right","play_name":"Nested","routes":[],"folder":"A/B/C"}]
    }))
    .unwrap();
    let encoded =
        core::quickshare::encode_snapshot(&snapshot, core::quickshare::Precision::Exact).unwrap();
    assert_eq!(
        core::quickshare::decode_share(&encoded).unwrap().folders,
        ["A", "A/B", "A/B/C"]
    );
    snapshot.kind = core::quickshare::ShareKind::Folder;
    snapshot.folder = "A/B".into();
    let encoded =
        core::quickshare::encode_snapshot(&snapshot, core::quickshare::Precision::Exact).unwrap();
    assert_eq!(
        core::quickshare::decode_share(&encoded).unwrap().folders,
        ["A/B", "A/B/C"]
    );
}

#[test]
fn folder_capacity_failure_leaves_the_table_unchanged() {
    let mut folders = (0..core::folder::MAX_FOLDERS - 1)
        .map(|index| index.to_string())
        .collect::<Vec<_>>();
    let before = folders.clone();
    assert!(core::folder::include(&mut folders, "Parent/Child").is_err());
    assert_eq!(folders, before);
}
