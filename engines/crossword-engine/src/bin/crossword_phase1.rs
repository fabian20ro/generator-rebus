use clap::Parser;

#[derive(Parser, Debug)]
struct Args {
    #[arg(long)]
    size: usize,
    #[arg(long)]
    words: String,
    #[arg(long)]
    seed: u64,
    #[arg(long, default_value_t = 1)]
    preparation_attempts: usize,
    #[arg(long)]
    step_time_budget_ms: Option<u64>,
    /// Fixed work benchmark. Disable wall-clock deadlines for all solver phases.
    #[arg(long, requires="templates_per_step", conflicts_with_all=["step_time_budget_ms","preparation_attempts"])]
    nodes_per_template: Option<std::num::NonZeroUsize>,
    #[arg(long, requires = "nodes_per_template")]
    templates_per_step: Option<std::num::NonZeroUsize>,
    /// Cost in remaining crossing choices per rarity level above 1.
    #[arg(long, requires = "nodes_per_template")]
    rarity_penalty: Option<u32>,
    /// Offline JSON map from normalized answers to nonnegative crossing costs.
    #[arg(long, requires="nodes_per_template",value_parser=read_costs)]
    repeat_costs: Option<std::collections::HashMap<String, u32>>,
    /// Apply repetition costs only after all existing ranking criteria tie.
    #[arg(long, requires = "repeat_costs")]
    repeat_ties_only: bool,
}

fn read_costs(path: &str) -> Result<std::collections::HashMap<String, u32>, String> {
    let data = std::fs::read(path).map_err(|e| e.to_string())?;
    serde_json::from_slice(&data).map_err(|e| e.to_string())
}

fn main() {
    let args = Args::parse();
    match crossword_engine::engine::run_with_options(
        args.size,
        &args.words,
        args.seed,
        args.preparation_attempts,
        args.step_time_budget_ms,
        args.nodes_per_template
            .zip(args.templates_per_step)
            .map(|(n, t)| crossword_engine::engine::FixedSearch {
                nodes: n,
                templates: t,
                rarity_penalty: args.rarity_penalty.unwrap_or_default(),
                repeat_costs: args.repeat_costs.unwrap_or_default(),
                repeat_ties_only: args.repeat_ties_only,
            }),
    ) {
        Ok(output) => {
            println!(
                "{}",
                serde_json::to_string(&output).expect("serialize engine output")
            );
        }
        Err(err) => {
            eprintln!("{err}");
            std::process::exit(1);
        }
    }
}
