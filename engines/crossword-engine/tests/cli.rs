#[test]
fn fixed_search_rejects_mixed_or_partial_budgets() {
    for extra in [
        vec!["--rarity-penalty", "5"],
        vec!["--repeat-costs", "unused"],
        vec!["--nodes-per-template", "1"],
        vec!["--templates-per-step", "1"],
        vec!["--nodes-per-template", "0", "--templates-per-step", "1"],
        vec![
            "--nodes-per-template",
            "1",
            "--templates-per-step",
            "1",
            "--step-time-budget-ms",
            "1",
        ],
        vec![
            "--nodes-per-template",
            "1",
            "--templates-per-step",
            "1",
            "--preparation-attempts",
            "2",
        ],
    ] {
        let output = std::process::Command::new(env!("CARGO_BIN_EXE_crossword_phase1"))
            .args(["--size", "7", "--words", "unused", "--seed", "42"])
            .args(&extra)
            .output()
            .unwrap();
        assert_eq!(output.status.code(), Some(2), "{extra:?}");
    }
}

#[test]
fn fixed_search_replays_across_processes() {
    let run = |threads: &str, extra: &[&str]| {
        let output = std::process::Command::new(env!("CARGO_BIN_EXE_crossword_phase1"))
            .env("RAYON_NUM_THREADS", threads)
            .args([
                "--size",
                "7",
                "--words",
                concat!(env!("CARGO_MANIFEST_DIR"), "/tests/fixtures/words.json"),
                "--seed",
                "42",
                "--nodes-per-template",
                "500",
                "--templates-per-step",
                "2",
            ])
            .args(extra)
            .output()
            .unwrap();
        assert!(
            output.status.success(),
            "{}",
            String::from_utf8_lossy(&output.stderr)
        );
        let mut result: serde_json::Value = serde_json::from_slice(&output.stdout).unwrap();
        assert_eq!(result["stats"]["effective_max_nodes"], 500);
        for field in ["elapsed_ms", "inward_elapsed_ms", "outward_elapsed_ms"] {
            result["stats"].as_object_mut().unwrap().remove(field);
        }
        result
    };
    let base = run("1", &[]);
    assert_eq!(base, run("2", &["--rarity-penalty", "0"]));
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("costs.json");
    let extra = ["--repeat-costs", path.to_str().unwrap()];
    std::fs::write(&path, "{}").unwrap();
    assert_eq!(base, run("1", &extra));
    let costs: std::collections::BTreeMap<_, _> = base["words"]
        .as_array()
        .unwrap()
        .iter()
        .map(|w| (w["normalized"].as_str().unwrap(), 100))
        .collect();
    let json = serde_json::to_string(&costs).unwrap();
    std::fs::write(&path, json).unwrap();
    let varied = run("1", &extra);
    assert!(
        varied["words"]
            .as_array()
            .unwrap()
            .iter()
            .any(|w| !costs.contains_key(w["normalized"].as_str().unwrap()))
    );
    assert_eq!(varied, run("2", &extra));
    let easy = run("1", &["--rarity-penalty", "100"]);
    assert!(
        easy["quality"]["average_rarity"].as_f64().unwrap()
            < base["quality"]["average_rarity"].as_f64().unwrap()
    );
}

#[test]
fn cli_emits_json() {
    let words_path =
        std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("tests/fixtures/words.json");
    let output = std::process::Command::new(env!("CARGO_BIN_EXE_crossword_phase1"))
        .args([
            "--size",
            "7",
            "--words",
            words_path.to_str().expect("words path"),
            "--seed",
            "42",
            "--preparation-attempts",
            "1",
        ])
        .output()
        .expect("run cli");
    assert!(
        output.status.success(),
        "stderr={}",
        String::from_utf8_lossy(&output.stderr)
    );
    let json: serde_json::Value = serde_json::from_slice(&output.stdout).expect("json");
    assert!(json.get("template").is_some());
    assert!(json.get("quality").is_some());
    assert!(json.get("words").is_some());
    assert!(
        json["words"]
            .as_array()
            .unwrap_or(&Vec::new())
            .iter()
            .all(|word| word
                .get("original")
                .and_then(|value| value.as_str())
                .is_some())
    );
    let stderr = String::from_utf8_lossy(&output.stderr);
    assert!(stderr.contains("inward grid"), "stderr={stderr}");
    assert!(stderr.contains("outward grid"), "stderr={stderr}");
    assert!(stderr.contains('+'), "stderr={stderr}");
}

#[test]
fn cli_invalid_size_fails_cleanly() {
    let words_path =
        std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("tests/fixtures/words.json");
    let output = std::process::Command::new(env!("CARGO_BIN_EXE_crossword_phase1"))
        .args([
            "--size",
            "6",
            "--words",
            words_path.to_str().expect("words path"),
            "--seed",
            "42",
            "--preparation-attempts",
            "1",
        ])
        .output()
        .expect("run cli");
    assert!(!output.status.success());
    assert!(
        String::from_utf8_lossy(&output.stderr).contains("unsupported size"),
        "stderr={}",
        String::from_utf8_lossy(&output.stderr)
    );
}

#[test]
fn dictionary_profile_cli_writes_sidecar_json() {
    let words_path =
        std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("tests/fixtures/words.json");
    let tempdir = tempfile::tempdir().expect("tempdir");
    let output_path = tempdir.path().join("words.profile.json");
    let output = std::process::Command::new(env!("CARGO_BIN_EXE_crossword_dictionary_profile"))
        .args([
            "--words",
            words_path.to_str().expect("words path"),
            "--output",
            output_path.to_str().expect("profile path"),
        ])
        .output()
        .expect("run profile cli");
    assert!(
        output.status.success(),
        "stderr={}",
        String::from_utf8_lossy(&output.stderr)
    );
    let json: serde_json::Value =
        serde_json::from_str(&std::fs::read_to_string(&output_path).expect("read profile"))
            .expect("profile json");
    assert!(json["sizes"].get("7").is_some());
    assert!(json["sizes"]["7"]["positional"].is_object());
}
