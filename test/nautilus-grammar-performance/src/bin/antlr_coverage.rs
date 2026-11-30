//! ANTLR rule coverage of a directory of already generated inputs (e.g. from grammarinator). The metric is the one of
//! the main binary: same rule universe, token vocabulary, antlr4-parse tracing and per-seed timeout (`antlr.rs`).
#[path = "../antlr.rs"]
#[allow(dead_code)]
mod antlr;

use std::collections::{BTreeSet, HashMap, HashSet};
use std::path::PathBuf;
use std::process::exit;
use std::time::{Duration, Instant};

const USAGE: &str = "usage: antlr_coverage --seeds-dir <dir> --start-rule <name> [--antlr-timeout <secs>] [--antlr-histogram <csv>] --antlr <g4>...";

fn fail(message: &str) -> ! {
    eprintln!("{message}");
    exit(1)
}

fn main() {
    let (mut seeds_dir, mut start_rule, mut histogram): (Option<PathBuf>, Option<String>, Option<String>) =
        (None, None, None);
    let mut antlr_timeout = 20u64;
    let mut g4: Vec<PathBuf> = Vec::new();
    let mut args = std::env::args().skip(1);
    while let Some(flag) = args.next() {
        let value = args.next().unwrap_or_else(|| fail(USAGE));
        match flag.as_str() {
            "--seeds-dir" => seeds_dir = Some(value.into()),
            "--start-rule" => start_rule = Some(value),
            "--antlr-timeout" => antlr_timeout = value.parse().unwrap_or_else(|_| fail(USAGE)),
            "--antlr-histogram" => histogram = Some(value),
            "--antlr" => g4.push(value.into()),
            _ => fail(USAGE),
        }
    }
    let (Some(seeds_dir), Some(start_rule)) = (seeds_dir, start_rule) else { fail(USAGE) };
    if g4.is_empty() {
        fail(USAGE);
    }

    let sources: Vec<String> = g4
        .iter()
        .map(|p| std::fs::read_to_string(p).unwrap_or_else(|e| fail(&format!("failed to read {}: {e}", p.display()))))
        .collect();
    let total: BTreeSet<String> =
        antlr::parser_rule_names(&sources).into_iter().chain(antlr::lexer_rule_names(&sources)).collect();

    let mut seeds: Vec<PathBuf> = std::fs::read_dir(&seeds_dir)
        .unwrap_or_else(|e| fail(&format!("cannot read {}: {e}", seeds_dir.display())))
        .map(|entry| entry.expect("unreadable seed directory entry").path())
        .filter(|path| path.is_file())
        .collect();
    seeds.sort();
    if seeds.is_empty() {
        fail("no seeds in the seed directory");
    }

    let vocabulary = antlr::build_token_vocabulary(&g4);
    let timeout = Duration::from_secs(antlr_timeout);
    let started = Instant::now();
    let mut cache: HashMap<Vec<u8>, (HashSet<String>, bool)> = HashMap::new(); // bool = timed out
    let mut counts: HashMap<String, usize> = HashMap::new();
    let (mut bytes_total, mut empty, mut timeouts) = (0usize, 0usize, 0usize);
    for path in &seeds {
        let bytes = std::fs::read(path).unwrap_or_else(|e| fail(&format!("cannot read {}: {e}", path.display())));
        bytes_total += bytes.len();
        let (rules, timed_out) = cache.entry(bytes).or_insert_with_key(|bytes| {
            let text = String::from_utf8_lossy(bytes);
            let trace = antlr::trace_rules(&g4, &start_rule, &text, &vocabulary, timeout);
            (trace.visited, trace.timed_out)
        });
        if *timed_out {
            timeouts += 1;
        } else if rules.is_empty() {
            empty += 1;
        }
        for rule in rules.iter() {
            *counts.entry(rule.clone()).or_default() += 1;
        }
    }

    let visited = total.iter().filter(|rule| counts.contains_key(*rule)).count();
    println!(
        "{}",
        serde_json::json!({
            "seeds": seeds.len(),
            "unique_seeds": cache.len(),
            "avg_seed_bytes": bytes_total as f64 / seeds.len() as f64,
            "antlr_start_rule": start_rule,
            "antlr_vocabulary_size": vocabulary.len(),
            "antlr_empty_traces": empty,
            "antlr_timeouts": timeouts,
            "antlr_rules_total": total.len(),
            "antlr_rules_visited": visited,
            "antlr_coverage": if total.is_empty() { 0.0 } else { visited as f64 / total.len() as f64 },
            "elapsed_secs": started.elapsed().as_secs_f64(),
        })
    );

    if let Some(path) = histogram {
        let mut csv = String::from("rule,seeds\n");
        for rule in &total {
            csv += &format!("{rule},{}\n", counts.get(rule).copied().unwrap_or(0));
        }
        std::fs::write(&path, csv).unwrap_or_else(|e| fail(&format!("cannot write {path}: {e}")));
    }
}
