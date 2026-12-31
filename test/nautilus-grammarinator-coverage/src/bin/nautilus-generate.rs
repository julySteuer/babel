//! Blackbox seed generator: <count> inputs from a Nautilus grammar, made like the fuzzer's generation stage
//! (src/main.rs: same generator, same tree depth), but without any coverage feedback.
//! usage: nautilus-generate <nautilus-grammar.py> <count> <out-dir> [extension]
//! Writes <out-dir>/<i>[.<extension>] for i in 0..count. An input over 1 MiB (the most AFL++ reads of a seed) is
//! replaced by a new one.
use std::path::Path;

use libafl::generators::nautilus::{NautilusContext, NautilusGenerator};
use libafl::inputs::nautilus::NautilusInput;
use libafl_bolts::current_nanos;
use libafl_bolts::rands::StdRand;

const TREE_DEPTH: usize = 60; // as in src/main.rs
const MAX_SIZE: usize = 1 << 20; // MAX_FILE of AFL++

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let (grammar, count, out, ext) = match args.as_slice() {
        [g, n, o] => (g, n, o, None),
        [g, n, o, e] => (g, n, o, Some(e)),
        _ => {
            eprintln!("usage: nautilus-generate <nautilus-grammar.py> <count> <out-dir> [extension]");
            std::process::exit(1);
        }
    };
    let count: usize = count.parse().expect("count must be a number");
    let context = NautilusContext::from_file(TREE_DEPTH, grammar).expect("failed to load nautilus grammar");
    let generator = NautilusGenerator::new(&context);
    let start = generator.nonterminal("START");
    let mut rand = StdRand::with_seed(current_nanos());
    let out = Path::new(out);
    std::fs::create_dir_all(out).unwrap();

    let (mut bytes, mut written, mut too_big) = (Vec::new(), 0, 0);
    while written < count {
        // what NautilusGenerator::generate does, without the fuzzer state it needs only for the random generator
        let mut input = NautilusInput::empty();
        let len = context.ctx.get_random_len_for_nt(&start);
        generator.generate_from_nonterminal(&mut rand, &mut input, start, len);
        bytes.clear();
        input.unparse(&context, &mut bytes);
        if bytes.len() > MAX_SIZE {
            too_big += 1;
            assert!(too_big <= 100 * count.max(1), "almost every generated input is over 1 MiB");
            continue;
        }
        let name = ext.map_or_else(|| written.to_string(), |e| format!("{written}.{e}"));
        std::fs::write(out.join(name), &bytes).unwrap();
        written += 1;
    }
    if too_big > 0 {
        eprintln!("{too_big} input(s) over 1 MiB were replaced");
    }
}
